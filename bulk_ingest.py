"""
Bulk ingest script for processing the `pdfs` folder.

This script loops through all PDFs in a specified directory and uploads them
to the FastAPI `/api/ingest` endpoint. It parses the company ID and fiscal year
from the filename if possible, otherwise it prompts or uses a default.
"""
import os
import sys
import glob
import requests

API_URL = "http://localhost:8000/api/ingest"

def main(pdf_folder):
    if not os.path.exists(pdf_folder):
        print(f"Error: Folder '{pdf_folder}' not found.")
        sys.exit(1)

    pdfs = glob.glob(os.path.join(pdf_folder, "**/*.pdf"), recursive=True)
    if not pdfs:
        print(f"No PDFs found in {pdf_folder}")
        return

    print(f"Found {len(pdfs)} PDFs to ingest. Make sure the FastAPI backend and Celery workers are running.")

    for path in pdfs:
        filename = os.path.basename(path)
        # Handle variations like ADOBE_2022_10K.pdf or APPLE_2023.pdf
        clean_name = filename.replace(".pdf", "")
        parts = clean_name.split("_")
        
        company_id = "unknown_company"
        fiscal_year = 2024
        
        # Look for a 4-digit year in the parts
        for part in parts:
            if part.isdigit() and len(part) == 4:
                fiscal_year = int(part)
                # The company is usually the first part before the year
                company_id = parts[0].lower()
                break
            
        if company_id == "unknown_company":
            # Fallback to older logic if no 4-digit year found
            if len(parts) >= 2 and parts[-1].isdigit():
                company_id = parts[0].lower()
                fiscal_year = int(parts[-1])
            else:
                parent_dir = os.path.basename(os.path.dirname(path))
                if parent_dir and parent_dir != "pdfs":
                    company_id = parent_dir.lower()

        company_name = company_id.upper() # Use UPPER case for a professional look in the UI

        print(f"\nUploading {filename} as {company_name} ({fiscal_year})...")
        try:
            with open(path, "rb") as f:
                files = {"file": (filename, f, "application/pdf")}
                data = {
                    "company_id": company_id,
                    "company_name": company_name,
                    "fiscal_year": fiscal_year,
                }
                resp = requests.post(API_URL, files=files, data=data)
            
            if resp.status_code == 200:
                print(f"✅ Queued: {resp.json().get('task_id')}")
            elif resp.status_code == 409:
                print("⏭️ Skipped: Already ingested (Duplicate)")
            else:
                print(f"❌ Failed: HTTP {resp.status_code} - {resp.text}")
        except Exception as e:
            print(f"Error connecting to backend: {e}")

if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else "./pdfs"
    main(folder)
