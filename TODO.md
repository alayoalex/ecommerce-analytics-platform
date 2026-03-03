El objetivo de este proyecto

1. Correr el seed.py script
[DONE] 2. Revisar si streamlit está cargando los datos desde la base de datos postgres o desde el datalake en la capa gold
3. Nessie en el docker-compose.yml (línea 209-217) está configurado con almacenamiento IN_MEMORY, lo cual está bien para desarrollo pero no persiste el catálogo entre reinicios.
4. Entender cada aspecto de la arquitectura:
   1. Frontend
   2. Backend
   3. Database
   4. Debezium
   5. Spark
   6. Minio (S3)
   7. Nessie
   8. Airflow
   9. Kafka
   10. Streamlit
