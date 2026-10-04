> **Nota (octubre 2026):** el data pipeline (Debezium, Kafka, MinIO, Nessie, Spark, Airflow y Streamlit) se eliminó del repo en `7fca129`. Los ítems 4.4 a 4.10 y los pasos 2 y 3 describen esa infraestructura y ya no corresponden al código actual; quedan en el historial de git. Los patrones de la sección 1 siguen siendo el objetivo de aprendizaje, pero necesitarán un nuevo punto de partida (por ejemplo, un pipeline batch sobre el dump de PostgreSQL).

El objetivo de este proyecto es replicar los problemas que resuelven las BigTech como modelado de datos, pipelines complejos, data quality, orquestación y optimización de queries, de modo que pueda practicar localmente el trabajo diario de un Data Engineer y prepararme para entrevistas.

Hasta ahora ya el setup está instalado completo. Los próximos pasos que he identificado son los siguientes:

1. [X] Correr el seed.py script
2. [X] Revisar si streamlit está cargando los datos desde la base de datos postgres o desde el datalake en la capa gold
3. [X] Nessie en el docker-compose.yml (línea 209-217) está configurado con almacenamiento IN_MEMORY, lo cual está bien para desarrollo pero no persiste el catálogo entre reinicios.
4. Entender cada aspecto de la arquitectura:
   1. [X] Frontend React
   2. [X] Backend FastAPI
   3. [X] Database Postgresql
   4. [x] Debezium
   5. [X] Spark and PySpark
   6. [X] Minio (S3)
   7. [X] Nessie
   8. [X] Airflow
   9. [x] Kafka
   10. [X] Streamlit

Además de lo anterior, la idea es que con este proyecto pueda:

1. Practicar los patrones en primer lugar antes que las herramientas específicas.
   1. diseñar schemas star/snowflake
   2. implementar slowly changing dimensions de tipo 2 (SCD2)
   3. manejar late-arriving data
   4. idempotencia en pipelines
   5. data quality checks
   6. backfill strategies

La idea es crear escenarios hipotéticos, problemas a solucionar, flujos críticos que se puedan utilizar como casos de uso de aprendizaje. Ahora mismo no implementes nada, vamos a ir paso a paso con el objetivo de extraer la mayor cantidad de experiencia y elevar las habilidades, el pensamiento crítico a nivel de arquitectura y a nivel técnico.
