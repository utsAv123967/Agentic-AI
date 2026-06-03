import os
import json
import requests
from requests.auth import HTTPBasicAuth
from flask import Flask, request, jsonify, send_from_directory
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__, static_folder="public", static_url_path="")

# ─── Config ───
SAP_BASE_URL = (os.getenv("SAP_BASE_URL") or "").rstrip("/")
SAP_SERVICE = os.getenv("SAP_SERVICE_NAME", "API_SUPPLIERINVOICE_PROCESS_SRV")
SAP_API_KEY = os.getenv("SAP_API_KEY")
SAP_USERNAME = os.getenv("SAP_USERNAME")
SAP_PASSWORD = os.getenv("SAP_PASSWORD")
USE_MOCK = os.getenv("USE_MOCK_DATA", "true").lower() == "true" or not SAP_BASE_URL

# ─── Mock Data (matches real SAP OData response) ───
MOCK_RESPONSE = {
    "d": {
        "__metadata": {
            "id": "https://<hostname>/sap/opu/odata/sap/API_SUPPLIERINVOICE_PROCESS_SRV/A_SupplierInvoice(SupplierInvoice='5105622615',FiscalYear='2019')",
            "uri": "https://<hostname>/sap/opu/odata/sap/API_SUPPLIERINVOICE_PROCESS_SRV/A_SupplierInvoice(SupplierInvoice='5105622615',FiscalYear='2019')",
            "type": "API_SUPPLIERINVOICE_PROCESS_SRV.A_SupplierInvoiceType"
        },
        "SupplierInvoice": "5105622615",
        "FiscalYear": "2019",
        "CompanyCode": "0001",
        "DocumentDate": "/Date(1562889600000)/",
        "PostingDate": "/Date(1562889600000)/",
        "SupplierInvoiceIDByInvcgParty": "REF",
        "InvoicingParty": "VENDOR1",
        "DocumentCurrency": "JPY",
        "InvoiceGrossAmount": "800",
        "UnplannedDeliveryCost": "0",
        "DocumentHeaderText": "",
        "ManualCashDiscount": "0",
        "PaymentTerms": "0003",
        "DueCalculationBaseDate": "/Date(1562889600000)/",
        "CashDiscount1Percent": "3.000",
        "CashDiscount1Days": "14",
        "CashDiscount2Percent": "2.000",
        "CashDiscount2Days": "20",
        "NetPaymentDays": "30",
        "PaymentBlockingReason": "P",
        "AccountingDocumentType": "RE",
        "BPBankAccountInternalID": "",
        "IndirectQuotedExchangeRate": "0.00000",
        "DirectQuotedExchangeRate": "0.81833",
        "TaxIsCalculatedAutomatically": True,
        "IsEUTriangularDeal": False,
        "to_SuplrInvcItemPurOrdRef": {
            "results": [
                {
                    "SupplierInvoice": "5105622615",
                    "FiscalYear": "2019",
                    "SupplierInvoiceItem": "1",
                    "PurchaseOrder": "4500050995",
                    "PurchaseOrderItem": "10",
                    "Plant": "0001",
                    "ReferenceDocument": "9151",
                    "ReferenceDocumentFiscalYear": "2018",
                    "TaxCode": "V0",
                    "DocumentCurrency": "JPY",
                    "SupplierInvoiceItemAmount": "400",
                    "PurchaseOrderQuantityUnit": "EA",
                    "QuantityInPurchaseOrderUnit": "2",
                    "IsNotCashDiscountLiable": False,
                    "ProductType": "2",
                    "ServiceEntrySheet": "9151",
                    "ServiceEntrySheetItem": "1"
                },
                {
                    "SupplierInvoice": "5105622615",
                    "FiscalYear": "2019",
                    "SupplierInvoiceItem": "2",
                    "PurchaseOrder": "4500050995",
                    "PurchaseOrderItem": "20",
                    "Plant": "0001",
                    "ReferenceDocument": "9151",
                    "ReferenceDocumentFiscalYear": "2018",
                    "TaxCode": "V0",
                    "DocumentCurrency": "JPY",
                    "SupplierInvoiceItemAmount": "400",
                    "PurchaseOrderQuantityUnit": "EA",
                    "QuantityInPurchaseOrderUnit": "2",
                    "IsNotCashDiscountLiable": False,
                    "ProductType": "2",
                    "ServiceEntrySheet": "9151",
                    "ServiceEntrySheetItem": "2"
                }
            ]
        },
        "to_SupplierInvoiceTax": {
            "results": [
                {
                    "SupplierInvoice": "5105622615",
                    "FiscalYear": "2019",
                    "TaxCode": "V0",
                    "SupplierInvoiceTaxCounter": "1",
                    "DocumentCurrency": "JPY",
                    "TaxAmount": "0",
                    "TaxBaseAmountInTransCrcy": "800"
                }
            ]
        },
        "to_SupplierInvoiceWhldgTax": {
            "results": []
        }
    }
}


def fetch_invoice_from_sap(invoice: str, fiscal_year: str) -> dict:
    """Call the real SAP OData API (sandbox-compatible)."""
    base = f"{SAP_BASE_URL}/sap/opu/odata/sap/{SAP_SERVICE}"
    invoice_path = f"A_SupplierInvoice(SupplierInvoice='{invoice}',FiscalYear='{fiscal_year}')"

    headers = {
        "Accept": "application/json",
        "DataServiceVersion": "2.0",
    }
    auth = None

    if SAP_API_KEY:
        headers["APIKey"] = SAP_API_KEY
    elif SAP_USERNAME and SAP_PASSWORD:
        auth = HTTPBasicAuth(SAP_USERNAME, SAP_PASSWORD)

    # Fetch PO line items
    url = f"{base}/{invoice_path}/to_SuplrInvcItemPurOrdRef?$top=50"
    print(f"[SAP] Calling: {url}")
    resp = requests.get(url, headers=headers, auth=auth, timeout=30)
    resp.raise_for_status()
    return resp.json()


# ─── Routes ───

@app.route("/")
def index():
    return send_from_directory("public", "index.html")


@app.route("/api/supplier-invoice")
def get_supplier_invoice():
    invoice = request.args.get("invoice", "").strip()
    fiscal_year = request.args.get("fiscalYear", "").strip()

    if not invoice or not fiscal_year:
        return jsonify({"message": "invoice and fiscalYear are required."}), 400

    if USE_MOCK:
        print(f"[MOCK] Returning sample data for Invoice={invoice}, FY={fiscal_year}")
        return jsonify(MOCK_RESPONSE)

    try:
        data = fetch_invoice_from_sap(invoice, fiscal_year)
        return jsonify(data)
    except requests.HTTPError as e:
        return jsonify({"message": f"SAP error: {e.response.status_code} – {e.response.text[:300]}"}), 502
    except Exception as e:
        return jsonify({"message": str(e)}), 500


if __name__ == "__main__":
    port = int(os.getenv("PORT", 3000))
    print(f"Server running on http://localhost:{port}")
    print(f"Mock mode: {'ON' if USE_MOCK else 'OFF'}")
    app.run(host="0.0.0.0", port=port, debug=True)
