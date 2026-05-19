
import pandas as pd
import numpy as np
import duckdb
import os
import glob
from datetime import datetime, timedelta

ROOT_PATH = "/prim-dev-p8-dbf-01"

EXTRACT_PATH = os.path.join(ROOT_PATH, "extract")
OUTPUT_ROOT = os.path.join(ROOT_PATH, "output")
MASTERDATA_ROOT = os.path.join(ROOT_PATH, "data", "masterdata")
OUTBOUND_PATH = os.path.join(ROOT_PATH, "outbound")

today = datetime.today()

current_sunday = (
    today - timedelta(days=(today.weekday() + 1) % 7)
).strftime("%Y%m%d")

week_output_folder = os.path.join(
    OUTPUT_ROOT,
    current_sunday
)

week_masterdata_folder = os.path.join(
    MASTERDATA_ROOT,
    current_sunday
)

os.makedirs(OUTBOUND_PATH, exist_ok=True)

extract_pattern = os.path.join(
    EXTRACT_PATH,
    "dbf_extract_*.csv"
)

extract_files = glob.glob(extract_pattern)

if not extract_files:
    raise FileNotFoundError("No extract files found")

ui_extract_file = max(
    extract_files,
    key=os.path.getmtime
)

driver_file = os.path.join(
    week_output_folder,
    "DriverBasedForecast.csv"
)

disagg_pcts_file = os.path.join(
    week_output_folder,
    "dbf_forecast_disagg_pcts.csv"
)

uom_file = os.path.join(
    week_masterdata_folder,
    "unit_of_measurement.csv"
)

required_files = [
    ui_extract_file,
    driver_file,
    disagg_pcts_file,
    uom_file
]

for file in required_files:
    if not os.path.exists(file):
        raise FileNotFoundError(f"Missing file: {file}")

print("Loading files...")

UI_Extract_File = pd.read_csv(
    ui_extract_file,
    low_memory=False
)

Disagg_Pcts = pd.read_csv(
    disagg_pcts_file,
    low_memory=False
)

Driver_Data = pd.read_csv(
    driver_file,
    low_memory=False
)

UOM = pd.read_csv(
    uom_file,
    low_memory=False
)

UI_Extract_File['syndicated_week'] = pd.to_datetime(
    UI_Extract_File['syndicated_week'],
    errors='coerce'
)

Disagg_Pcts['Week_End'] = pd.to_datetime(
    Disagg_Pcts['Week_End'],
    errors='coerce'
)

Driver_Data['CAL_YEAR_WEEK'] = pd.to_datetime(
    Driver_Data['CAL_YEAR_WEEK'],
    errors='coerce'
)

UI_Extract_File = UI_Extract_File.dropna(
    subset=['syndicated_week']
)

Disagg_Pcts = Disagg_Pcts.dropna(
    subset=['Week_End']
)

Driver_Data = Driver_Data.dropna(
    subset=['CAL_YEAR_WEEK']
)

Disagg_Pcts = Disagg_Pcts[
    Disagg_Pcts['Value_Type'] == 'Forecast'
]

def clean_str(col):
    return (
        col.astype(str)
        .str.strip()
        .str.upper()
    )

UI_Extract_File['customer_channel_clean'] = clean_str(
    UI_Extract_File['customer_channel']
)

Disagg_Pcts['Syndicated_Channel_clean'] = clean_str(
    Disagg_Pcts['Syndicated_Channel']
)

UI_Extract_File['sales_org_clean'] = clean_str(
    UI_Extract_File['sales_org']
)

Disagg_Pcts['sales_org_clean'] = clean_str(
    Disagg_Pcts['sales_org']
)

UI_Extract_File['aop_clean'] = clean_str(
    UI_Extract_File['aop_mapping']
)

Disagg_Pcts['aop_clean'] = clean_str(
    Disagg_Pcts['AOP']
)

UI_Extract_File = (
    UI_Extract_File
    .groupby(
        [
            'sales_org_clean',
            'syndicated_week',
            'aop_clean',
            'customer_channel_clean'
        ],
        as_index=False
    )['total_forecast']
    .sum()
)

Disagg_Output = duckdb.query("""
SELECT
    A.sales_org_clean AS SALESORG,
    '01' AS DISTR_CHAN,
    CAST(B.pricing_reference_matl AS VARCHAR) AS PRICE_REF_MATL,
    CAST(B.cl4 AS VARCHAR) AS CUSTOMER_L4,
    A.syndicated_week AS CAL_YEAR_WEEK,
    'CE' AS UNIT_OF_MEASURE,
    A.total_forecast * COALESCE(B.pct_share,1) AS DB_FORECAST_QTY
FROM UI_Extract_File A
LEFT JOIN Disagg_Pcts B
ON A.sales_org_clean = B.sales_org_clean
AND A.syndicated_week = B.Week_End
AND A.aop_clean = B.aop_clean
AND A.customer_channel_clean = B.Syndicated_Channel_clean
""").to_df()

Disagg_Output["SALES_AREA"] = (
    Disagg_Output["SALESORG"] +
    Disagg_Output["DISTR_CHAN"]
)

required_cols = [
    "SALESORG",
    "DISTR_CHAN",
    "PRICE_REF_MATL",
    "CUSTOMER_L4",
    "CAL_YEAR_WEEK",
    "UNIT_OF_MEASURE",
    "DB_FORECAST_QTY",
    "SALES_AREA"
]

final_df = pd.concat([
    Driver_Data[required_cols],
    Disagg_Output[required_cols]
], ignore_index=True)

final_df = (
    final_df
    .groupby(required_cols[:-1], as_index=False)
    ["DB_FORECAST_QTY"]
    .sum()
)

UOM["pricing_ref_matl"] = (
    UOM["pricing_ref_matl"]
    .astype(str)
)

final_df["PRICE_REF_MATL"] = (
    final_df["PRICE_REF_MATL"]
    .astype(str)
)

final_df = final_df.merge(
    UOM[["pricing_ref_matl","ce_factor"]],
    left_on="PRICE_REF_MATL",
    right_on="pricing_ref_matl",
    how="left"
)

final_df["DB_FORECAST_QTY"] = np.where(
    final_df["ce_factor"].notna(),
    final_df["DB_FORECAST_QTY"] / final_df["ce_factor"],
    0
)

final_df["UNIT_OF_MEASURE"] = "EA"

final_df["DISTR_CHAN"] = (
    final_df["DISTR_CHAN"]
    .astype(str)
    .str.zfill(2)
)

final_df["CUSTOMER_L4"] = (
    pd.to_numeric(
        final_df["CUSTOMER_L4"],
        errors="coerce"
    )
    .fillna(0)
    .astype(int)
    .astype(str)
    .str.zfill(10)
)

final_df["CAL_YEAR_WEEK"] = pd.to_datetime(
    final_df["CAL_YEAR_WEEK"],
    errors="coerce"
).dt.strftime("%d-%b-%y")

final_df["DB_FORECAST_QTY"] = (
    pd.to_numeric(
        final_df["DB_FORECAST_QTY"],
        errors="coerce"
    )
    .fillna(0)
    .round()
    .astype(int)
)

final_columns = [
    "SALESORG",
    "DISTR_CHAN",
    "PRICE_REF_MATL",
    "CUSTOMER_L4",
    "CAL_YEAR_WEEK",
    "UNIT_OF_MEASURE",
    "DB_FORECAST_QTY"
]

final_df = final_df[final_columns]

timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")

final_output_file = os.path.join(
    OUTBOUND_PATH,
    f"DriverBasedForecast_{timestamp}.csv"
)

final_df.to_csv(
    final_output_file,
    index=False
)

print("Pipeline completed")
print(final_output_file)
