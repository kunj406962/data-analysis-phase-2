import azure.functions as func
from azure.storage.blob import BlobServiceClient
import pandas as pd
import io
import json
import os
from datetime import datetime

app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)

@app.route(route="process")
def process_nutritional_data(req: func.HttpRequest) -> func.HttpResponse:

    start_time = datetime.now()
    print(f"[{start_time}] Starting nutritional data processing...")

    # -------------------------------------------------------
    # Pull connection string from environment variable (secure)
    # Set this in Azure Function App > Configuration > App Settings
    # Key: AZURE_STORAGE_CONNECTION_STRING
    # -------------------------------------------------------
    connect_str = os.environ.get("AZURE_STORAGE_CONNECTION_STRING")

    if not connect_str:
        return func.HttpResponse(
            json.dumps({"error": "Storage connection string not configured."}),
            status_code=500,
            mimetype="application/json"
        )

    try:
        blob_service_client = BlobServiceClient.from_connection_string(connect_str)
        print(f"[{datetime.now()}] Connected to Azure Blob Storage")

        container_name = "datasets"
        blob_name = "All_Diets.csv"

        container_client = blob_service_client.get_container_client(container_name)
        blob_client = container_client.get_blob_client(blob_name)

        print(f"[{datetime.now()}] Downloading blob: {blob_name}")
        stream = blob_client.download_blob().readall()
        df = pd.read_csv(io.BytesIO(stream))

        print(f"[{datetime.now()}] Loaded {len(df)} records. Cleaning data...")
        df.fillna(df.mean(numeric_only=True), inplace=True)

        # Average macronutrients by diet type
        avg_macros = df.groupby("Diet_type")[["Protein(g)", "Carbs(g)", "Fat(g)"]].mean()

        # Top 5 protein-rich recipes per diet type
        top_protein = df.sort_values("Protein(g)", ascending=False).groupby("Diet_type").head(5)
        top_protein_summary = {}
        for diet_type in df["Diet_type"].unique():
            diet_data = top_protein[top_protein["Diet_type"] == diet_type][["Recipe_name", "Protein(g)"]].head(5)
            top_protein_summary[str(diet_type)] = diet_data.to_dict("records")

        # Highest protein diet
        highest_protein_diet = avg_macros["Protein(g)"].idxmax()
        highest_protein_value = avg_macros["Protein(g)"].max()

        # Most common cuisines per diet type
        common_cuisines = {}
        for diet_type in df["Diet_type"].unique():
            cuisine_counts = df[df["Diet_type"] == diet_type]["Cuisine_type"].value_counts().head(3)
            common_cuisines[str(diet_type)] = cuisine_counts.to_dict()

        # Recipe count per diet type
        recipe_counts = df.groupby("Diet_type").size().to_dict()
        recipe_counts = {str(k): int(v) for k, v in recipe_counts.items()}

        end_time = datetime.now()
        execution_ms = int((end_time - start_time).total_seconds() * 1000)

        results = {
            "processing_timestamp": end_time.isoformat(),
            "execution_time_ms": execution_ms,
            "total_recipes_processed": int(len(df)),
            "diet_types_analyzed": int(len(avg_macros)),
            "average_macronutrients_by_diet": avg_macros.reset_index().to_dict("records"),
            "top_protein_recipes_by_diet": top_protein_summary,
            "highest_protein_diet": {
                "diet_type": str(highest_protein_diet),
                "average_protein_g": float(highest_protein_value)
            },
            "common_cuisines_by_diet": common_cuisines,
            "recipe_counts_by_diet": recipe_counts
        }

        return func.HttpResponse(
            json.dumps(results),
            status_code=200,
            mimetype="application/json",
            headers={
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET, OPTIONS",
                "Access-Control-Allow-Headers": "*"
            }
        )

    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        print(f"[{datetime.now()}] Error: {str(e)}\n{error_details}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )