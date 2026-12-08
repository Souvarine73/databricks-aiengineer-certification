# Beyond the Notes

Temas del examen que los apuntes no cubren (o cubren poco), explicados para un data engineer.
Verificado en la documentación el 8-dic-2026. **El código son esquemas: aún no se ha probado en el workspace.**

| # | Tema | D |
|---|---|---|
| 1 | Librerías de extracción | D2 |
| 2 | Elegir modelo: model cards y métricas | D3 |
| 3 | `pyfunc`: pre/post-processing | D4 |
| 4 | `log_model` y registro en Unity Catalog | D4 |
| 5 | Desplegar y consultar un endpoint | D4 |
| 6 | Autenticación | D4 |
| 7 | Prompt Registry | D4 |
| 8 | Crear y sincronizar el índice por código | D4 |
| 9 | `ai_query` en batch | D4 |
| 10 | Licencias y aspectos legales | D5 |
| 11 | Inference tables y data profiling | D6 |

**Diccionario mínimo**
- **Endpoint:** una URL con un programa encendido esperando peticiones.
- **Model Serving:** el servicio de Databricks que enciende esos endpoints.
- **MLflow:** la herramienta que empaqueta, versiona y evalúa modelos.
- **Chain / agent:** tu código que llama al LLM. La chain sigue pasos fijos; el agent deja que el LLM decida el siguiente.

---

## 1. Librerías de extracción (D2)

**Qué es.** Antes de trocear un documento hay que sacarle el texto. Es la fase *Extract* de tu ETL, y la librería depende del formato.

| Fuente | Librería |
|---|---|
| PDF con texto | `pypdf` (antes `PyPDF2`) |
| Imagen o PDF escaneado (OCR = leer letras de una imagen) | Tesseract (`pytesseract` en Python) |
| HTML | `BeautifulSoup`, `lxml` |
| Mezcla de formatos (PDF, Word…) | `unstructured` |
| Opción nativa de Databricks | `ai_parse_document` |

```python
from bs4 import BeautifulSoup
text = BeautifulSoup(html, "html.parser").get_text(separator=" ", strip=True)
```

**En el examen.** Te dan el formato de origen y pides la librería. Con *LEAST effort* y tablas o layout complejo en Databricks, `ai_parse_document`.
**Trampa.** `pypdf` no lee un PDF escaneado: ahí no hay texto, solo una imagen.

Docs: [Unstructured data pipeline for RAG](https://docs.databricks.com/aws/en/agents/tutorials/ai-cookbook/quality-data-pipeline-rag)

---

## 2. Elegir modelo: model cards y métricas (D3)

**Qué es.** Una **model card** es la ficha técnica del modelo: para qué sirve, idiomas, tamaño de contexto (cuánto texto admite), licencia y resultados en benchmarks (exámenes estándar).

| Métrica / benchmark | Mide | Úsala para |
|---|---|---|
| **BLEU** | Coincidencia de palabras con una referencia (precision) | Traducción |
| **ROUGE** | Cuánto de la referencia aparece (recall) | Resumen |
| **Perplexity** | Lo "sorprendido" que está el modelo al predecir; menor es mejor | Calidad del lenguaje |
| **Toxicity** | Contenido ofensivo | Seguridad |
| **MTEB** | Ranking de **embedding** models (los que convierten texto en números) | Elegir embeddings |
| **MMLU** | Preguntas de conocimiento general | Comparar LLMs |

**En el examen.** "Choose the model for task X with constraint Y": mira tarea, tamaño de contexto, coste, latencia y licencia. El modelo más grande no suele ser la respuesta si piden coste o latencia.
**Trampa.** Usar un benchmark de LLM para elegir embeddings, o BLEU/ROUGE para respuestas abiertas (ahí van los LLM judges: un LLM que puntúa a otro).

Docs: [LLM evaluation best practices](https://www.databricks.com/blog/best-practices-and-methods-llm-evaluation) · MTEB es conocimiento general, no verificado en docs de Databricks.

---

## 3. `pyfunc`: pre/post-processing (D4)

**Qué es.** Una plantilla de MLflow para meter **tu código Python** dentro de un endpoint. Como un job con tres tareas: preparar entrada → llamar al modelo → revisar salida.

```python
import mlflow

class MyModel(mlflow.pyfunc.PythonModel):
    def load_context(self, context):                # opcional: una vez, al arrancar
        self.chain = build_chain()                  # build_chain() lo defines tú

    def predict(self, context, model_input):        # obligatorio: en cada petición
        text = model_input["claim"][0].lower()      # pre-processing
        answer = self.chain.invoke(text)            # llamada al LLM
        return answer.strip()                       # post-processing
```

**En el examen.** "La lógica debe ejecutarse dentro del endpoint, siempre" → `pyfunc`. Para agentes conversacionales, `ResponsesAgent` (misma idea, con formato de mensajes fijo).
**Trampa.** Poner la lógica en el cliente (cada app tendría que repetirla) o en una tool (solo se ejecuta si el LLM decide). Los guardrails solo traen filtros predefinidos.

Docs: [Deploy Python code with Model Serving](https://docs.databricks.com/aws/en/machine-learning/model-serving/deploy-custom-python-code)

---

## 4. `log_model` y registro en Unity Catalog (D4)

**Qué es.** **Log** = guardar el modelo con sus dependencias (como construir un wheel). **Register** = publicarlo en UC con nombre y versión (como una tabla con historial).

```python
mlflow.set_registry_uri("databricks-uc")
with mlflow.start_run():
    mlflow.pyfunc.log_model(
        name="my_model",
        python_model=MyModel(),
        input_example={"claim": ["Water damage"]},       # de aquí se infiere la signature
        pip_requirements=["mlflow"],                     # añade tus librerías
        registered_model_name="workspace.genai_cert.my_model",
    )
```

| Término | Significado |
|---|---|
| **Flavor** | El tipo de modelo: `mlflow.pyfunc`, `mlflow.langchain`… |
| **Signature** | El schema de entrada y salida. UC la **exige** para registrar |
| **`input_example`** | Una fila de muestra |
| **`resources`** | De qué depende (ver tema 6) |

**En el examen.** Componentes de un RAG registrado: flavor, embedding model, retriever, dependencias y signature.
**Trampa.** Nombre de dos niveles: en UC es siempre `catalog.schema.model`.

Docs: [mlflow.pyfunc](https://mlflow.org/docs/latest/python_api/mlflow.pyfunc.html) · [Log an agent](https://docs.databricks.com/aws/en/generative-ai/agent-framework/log-agent)

---

## 5. Desplegar y consultar un endpoint (D4)

**Qué es.** Desplegar = encender una versión registrada en una URL.

Flow: log → register → deploy → query

```python
from databricks import agents
deployment = agents.deploy("workspace.genai_cert.my_agent", 1)   # modelo UC, versión

from mlflow.deployments import get_deploy_client
client = get_deploy_client("databricks")
client.predict(endpoint="my-endpoint",
               inputs={"dataframe_records": [{"claim": "Water damage"}]})
```

`agents.deploy()` crea: endpoint con autoscaling, credenciales para los `resources`, tracing, Review App (para que expertos opinen) e inference tables.

**Formas de consultar:** OpenAI client, REST (`POST …/serving-endpoints/<name>/invocations`), `ai_query`, AI Playground. Hace falta el permiso `CAN QUERY`.

**En el examen.** Un modelo "normal" se despliega con Model Serving; un agente, con `agents.deploy()`.
**Ojo, ha cambiado.** Para agentes nuevos, la documentación actual recomienda Agent Bricks CLI / Databricks Apps (DEP1, DEP8). El examen puede seguir preguntando por Model Serving.

Docs: [Deploy an agent](https://docs.databricks.com/aws/en/agents/custom-agents/model-serving/deploy-agent) · [Query agents](https://docs.databricks.com/aws/en/agents/query-llms)

---

## 6. Autenticación (D4)

**Qué es.** Con qué identidad llama tu agente a otros recursos. Como elegir la cuenta con la que corre un job. (**Service principal** = usuario de máquina, no de persona.)

| Método | Identidad | Cuándo |
|---|---|---|
| **Automatic passthrough** (`resources=`) | Service principal temporal creado por Databricks | Por defecto, el más sencillo |
| **On-behalf-of-user (OBO)** | El usuario que hace la pregunta | Cada usuario ve solo sus datos |
| **Manual** (OAuth en secrets) | Tu service principal | Recursos no soportados por passthrough |

```python
from mlflow.models.resources import DatabricksServingEndpoint, DatabricksVectorSearchIndex
resources = [
    DatabricksServingEndpoint(endpoint_name="databricks-meta-llama-3-3-70b-instruct"),
    DatabricksVectorSearchIndex(index_name="workspace.genai_cert.chunks_index"),
]   # se pasa a log_model(resources=resources)
```

**En el examen.** Sistema **externo** que llama a tu endpoint → service principal con OAuth. "Respetar los permisos de cada usuario" → OBO.
**Trampa.** Usar un PAT (token personal) en producción, o escribir secretos en el código.

Docs: [Authentication for Model Serving agents](https://docs.databricks.com/aws/en/agents/custom-agents/model-serving/agent-authentication-model-serving)

---

## 7. MLflow Prompt Registry (D4)

**Qué es.** Git para tus prompts, guardado en UC. Cada **versión** es inmutable; un **alias** (`production`) es una etiqueta que puedes mover a otra versión.

```python
import mlflow
name = "workspace.genai_cert.support_prompt"
mlflow.genai.register_prompt(name=name, template="Answer: {{question}}")   # crea una versión
mlflow.genai.set_prompt_alias(name=name, alias="production", version=1)    # mueve la etiqueta
prompt = mlflow.genai.load_prompt(f"prompts:/{name}@production")
prompt.format(question="How do I reset it?")
```

**En el examen.** "Cambiar o revertir el prompt sin redesplegar" → mover el alias.
**Trampa.** `register_prompt` crea una versión pero **no** mueve el alias.

Docs: [Prompt Registry](https://docs.databricks.com/aws/en/mlflow3/genai/prompt-version-mgmt/prompt-registry/)

---

## 8. Crear y sincronizar el índice por código (D4)

**Qué es.** El índice es una copia "buscable por significado" de tu tabla Delta. Un **Delta Sync index** la mantiene al día leyendo el Change Data Feed (CDF).

```python
# %pip install databricks-ai-search
from databricks.ai_search.client import AISearchClient

client = AISearchClient()
client.create_endpoint(name="cert_search", endpoint_type="STANDARD")      # el "servidor"
client.create_delta_sync_index(
    endpoint_name="cert_search",
    source_table_name="workspace.genai_cert.chunks_by_section",           # con CDF
    index_name="workspace.genai_cert.chunks_index",
    primary_key="chunk_id",
    pipeline_type="TRIGGERED",
    embedding_source_column="chunk_text",                                 # texto a vectorizar
    embedding_model_endpoint_name="databricks-gte-large-en",
)
client.get_index(index_name="workspace.genai_cert.chunks_index").sync()
```

| `pipeline_type` | Cuándo sincroniza | Elige si… |
|---|---|---|
| `TRIGGERED` | Cuando tú lo pides | Coste bajo, datos que cambian por lotes |
| `CONTINUOUS` | Solo, casi en tiempo real | Necesitas frescura (cuesta más) |

**Nombres.** Vector Search se llama ahora **AI Search**. El examen y el código antiguo usan `VectorSearchClient`.
**Trampa.** Activar CDF no sincroniza nada por sí solo en modo `TRIGGERED`: hay que llamar a `.sync()`.

Docs: [Create AI Search endpoints and indexes](https://docs.databricks.com/aws/en/ai-search/create-ai-search)

---

## 9. `ai_query` en batch (D4)

**Qué es.** Aplicar un LLM a **cada fila** de una tabla, como si fuera una función más de Spark.

```python
from pyspark.sql import functions as F

df = spark.table("workspace.genai_cert.support_tickets").withColumn(
    "result",
    F.expr("""ai_query(
        'system.ai.meta-llama-3-3-70b-instruct',
        concat('Summarize: ', body),
        failOnError => false)"""),
)
```

SQL: `SELECT ai_query('<model>', concat('Summarize: ', body), failOnError => false) FROM t`

| Parámetro | Para qué |
|---|---|
| `failOnError` (por defecto `true`) | Con `false`, una fila que falla no tumba el job: devuelve resultado y error |
| `responseFormat` | Forzar una salida estructurada (JSON) |

**En el examen.** "Procesar millones de filas sin tiempo real" → `ai_query` en batch, no un endpoint llamado fila a fila desde un bucle.
**Trampa.** `failOnError => false` cambia el tipo de la columna a STRUCT.

Docs: [ai_query](https://docs.databricks.com/aws/en/sql/language-manual/functions/ai_query)

---

## 10. Licencias y aspectos legales (D5)

**Qué es.** Hay **dos** licencias que revisar: la de los **datos** que metes en el RAG y la del **modelo** que usas.

- **Datos:** que algo esté en internet no significa que puedas usarlo. Revisa copyright, términos de uso y si permite uso comercial.
- **Modelos:** cada uno tiene la suya (Apache 2.0 es muy permisiva; Llama usa la *Community License* de Meta, con política de uso aceptable). En Databricks, cumplirla es **responsabilidad tuya**.

**En el examen.** "¿Qué hacer antes de usar esta fuente en un producto comercial?" → comprobar la licencia; si no lo permite, pedir permiso o cambiar de fuente.
**Trampa.** Creer que resumir, trocear o convertir en embeddings elimina las restricciones, o que enmascarar PII resuelve un problema de copyright.

Docs: [Applicable model terms](https://docs.databricks.com/aws/en/machine-learning/model-serving/acceptable-use-models) · La parte de datos es criterio general, no está en la documentación revisada.

---

## 11. Inference tables y data profiling (D6)

**Qué es.**
- **Inference table:** el log de tu endpoint en una tabla Delta (cada petición y respuesta).
- **Data profiling** (antes Lakehouse Monitoring): estadísticas y **drift** (cambio de los datos con el tiempo) sobre una tabla.

| Tipo de perfil | Para |
|---|---|
| `InferenceLog` | Logs de un modelo: añade métricas de calidad |
| `TimeSeries` | Tablas con timestamp: compara ventanas de tiempo |
| `Snapshot` | La tabla entera en cada refresco |

**Dos generaciones de inference tables:** las legacy (`auto_capture_config`) están *deprecated*; las sustituyen las de AI Gateway (`inference_table_config`). La latencia cambia de columna entre versiones (`execution_duration_ms` frente a `latency_ms`) y no miden lo mismo.

**En el examen.** "Auditar o depurar lo que preguntan los usuarios" → inference tables. "Detectar que la calidad se degrada con el tiempo" → profiling sobre esa tabla.
**Trampa.** Cambiar a mano el schema o el nombre de la inference table puede romper el logging.

Docs: [Inference tables](https://docs.databricks.com/aws/en/ai-gateway/inference-tables) · [Data profiling](https://docs.databricks.com/aws/en/lakehouse-monitoring/create-monitor-api)
