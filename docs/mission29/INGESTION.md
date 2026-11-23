# Mission 29 ingestion

Ingestion capacity is `m29-ingestion-v1` and `FAIL`. The measured gap is 5,301 blocks after 9,544,049. Job 109 stays paused at cursor 9,544,050. Throughput stays null. The code facts are batch 24 and one commit per block. The job was not resumed.

The table is `btbs.performance_ingestion`, revision `0180_performance_ingestion`. `tests/test_mission29_ingestion.py` passed and rolled the row back.
