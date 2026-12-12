import os
import time
import pandas as pd
from dotenv import load_dotenv
from google import genai
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from schema import ProductSpec

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")


def get_genai_client() -> genai.Client:
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("Missing GEMINI_API_KEY in environment or .env file.")
    return genai.Client(api_key=api_key)


def extract_batch(batch_df: pd.DataFrame, client: genai.Client | None = None) -> list[dict]:
    """Send a batch of raw SKU titles to Gemini and enforce Pydantic ProductSpec validation."""
    active_client = client or get_genai_client()
    items_text = "\n".join([f"row_id={idx}: {row['Product_Name']}" for idx, row in batch_df.iterrows()])
    prompt = f"""
You are a senior Data Engineer extracting structured hardware attributes from e-commerce SKU titles.
Strictly obey the JSON schema and these zero-hallucination rules:
1. Never guess attributes absent from the title; return null when unspecified.
2. Normalize `brand` to uppercase (e.g., APPLE, ACER, ASUS, DELL, HP, LENOVO, MSI, GIGABYTE).
3. Extract `screen_inch` from explicit inch tokens or model-series screen codes (e.g., "13-inch", "S14", "LITE 16", "AL15", "X1504", "15-FC" -> 13.0, 14.0, 16.0, 15.0); return null for headless desktops like Mac mini.
4. Convert TB storage tokens to integer GB (1TB -> 1024).

Product SKUs:
{items_text}
"""
    for attempt in range(3):
        try:
            response = active_client.models.generate_content(
                model=MODEL_NAME,
                contents=prompt,
                config={
                    "response_mime_type": "application/json",
                    "response_schema": list[ProductSpec],
                    "temperature": 0.0,
                },
            )
            return [item.model_dump() for item in response.parsed]
        except Exception as e:
            backoff_sec = 2 ** (attempt + 1)
            print(f"[Retry {attempt + 1}/3] Gemini batch error: {e} (sleeping {backoff_sec}s)")
            time.sleep(backoff_sec)
    return []


def format_worksheet(ws, currency_cols=None):
    currency_cols = currency_cols or set()
    header_fill = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    data_font = Font(name="Calibri", size=11, color="1E293B")
    thin_side = Side(style="thin", color="CBD5E1")
    cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    ws.freeze_panes = "A2"
    ws.row_dimensions[1].height = 28
    col_names = [cell.value for cell in ws[1]]

    for col_idx in range(1, ws.max_column + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = cell_border

    for row_idx in range(2, ws.max_row + 1):
        ws.row_dimensions[row_idx].height = 22
        is_even = (row_idx % 2 == 0)
        for col_idx in range(1, ws.max_column + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.font = data_font
            cell.border = cell_border
            if is_even:
                cell.fill = zebra_fill

            col_name = col_names[col_idx - 1]
            if col_name in currency_cols:
                cell.number_format = "#,##0.00" if isinstance(cell.value, float) and not cell.value.is_integer() else "#,##0"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif col_name in {"RAM_GB", "Storage_GB", "Screen_Inch", "Total_Models"}:
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    for col_idx in range(1, ws.max_column + 1):
        col_letter = get_column_letter(col_idx)
        max_len = max((len(str(ws.cell(row=r, column=col_idx).value or "")) for r in range(1, ws.max_row + 1)), default=10)
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 14), 55)


def run_pipeline(input_excel: str = "input_products.xlsx", batch_size: int = 20):
    client = get_genai_client()
    df = pd.read_excel(input_excel, sheet_name="Products_Data")
    df["row_id"] = df.index
    total_rows = len(df)

    print(f"[Pipeline] Enriching {total_rows} SKUs (batch_size={batch_size})...")
    extracted_records = []

    for start in range(0, total_rows, batch_size):
        end = min(start + batch_size, total_rows)
        print(f"  -> Batch rows {start + 1}..{end} ({MODEL_NAME})")
        batch_df = df.iloc[start:end]
        results = extract_batch(batch_df, client=client)
        extracted_records.extend(results)
        time.sleep(1.5)

    spec_df = pd.DataFrame(extracted_records).rename(columns={
        "brand": "Brand",
        "device_type": "Device_Type",
        "ram_gb": "RAM_GB",
        "storage_gb": "Storage_GB",
        "screen_inch": "Screen_Inch",
        "color": "Color",
    })

    merged_df = pd.merge(df, spec_df, on="row_id", how="left").drop(columns=["row_id"])
    cols_order = ["Brand", "Device_Type", "Screen_Inch", "RAM_GB", "Storage_GB", "Color", "Price_THB", "Product_Name", "Product_URL"]
    merged_df = merged_df[[c for c in cols_order if c in merged_df.columns]]

    brand_summary = merged_df.groupby("Brand", as_index=False).agg(
        Total_Models=("Product_Name", "count"),
        Avg_Price_THB=("Price_THB", "mean"),
        Min_Price_THB=("Price_THB", "min"),
        Max_Price_THB=("Price_THB", "max"),
    ).sort_values(by="Total_Models", ascending=False)
    brand_summary["Avg_Price_THB"] = brand_summary["Avg_Price_THB"].round(2)

    output_file = "enriched_products_report.xlsx"
    price_cols = {"Price_THB", "Avg_Price_THB", "Min_Price_THB", "Max_Price_THB"}
    with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
        merged_df.to_excel(writer, sheet_name="Enriched_Products", index=False)
        brand_summary.to_excel(writer, sheet_name="Brand_Analytics", index=False)
        format_worksheet(writer.sheets["Enriched_Products"], currency_cols=price_cols)
        format_worksheet(writer.sheets["Brand_Analytics"], currency_cols=price_cols)

    print(f"[Done] Wrote '{output_file}' across {len(brand_summary)} brands.")


if __name__ == "__main__":
    run_pipeline()
