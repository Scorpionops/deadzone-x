from pathlib import Path

# Project root: D:\ARIX-GROUPS\DEADZONE-X
BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = BASE_DIR / "data"
LOGS_DIR = BASE_DIR / "logs"

DATA_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "deadzone.db"

NODE_ID = "NODE-01"
SECTOR = "SECTOR-04"

# Event types & priority weights
EVENT_PRIORITIES = {
    "HUMAN_INTRUDER": 10,
    "VEHICLE_MOVEMENT": 7,
    "SENSOR_FAULT": 5,
    "WIND_NOISE": 1,
}

# Simulated link settings
PRIMARY_LINK = "PRIMARY_VHF"
SECONDARY_LINK = "SECONDARY_LORA"