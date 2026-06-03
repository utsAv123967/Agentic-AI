# SAP Vendor Invoice Viewer

A simple vanilla HTML, CSS, and JavaScript frontend with a small Node.js backend that can display SAP vendor invoice data.

## What it does

- Loads a supplier invoice through a backend GET proxy that matches the SAP request shape.
- Expands item GL account, tax, and withholding tax data.
- Displays the returned SAP payload in a formatted table and JSON view.
- Falls back to sample data when SAP is not configured.

## SAP setup

The SAP Business Accelerator Hub overview page for `OP_API_SUPPLIERINVOICE_PROCESS_SRV` is sign-in protected, so this project is set up as a configurable OData proxy.

Set these values in `.env`:

- `SAP_BASE_URL`: your SAP system base URL
- `SAP_SERVICE_NAME`: defaults to `OP_API_SUPPLIERINVOICE_PROCESS_SRV`
- `SAP_ENTITY_SET`: optional exact entity set name if you already know it
- `SAP_AUTH_HEADER`, `SAP_BEARER_TOKEN`, or `SAP_USERNAME`/`SAP_PASSWORD`: authentication for the SAP service

If you do not have a live SAP connection yet, leave `USE_MOCK_DATA=true` to preview the UI.

## Run locally

```bash
npm install
npm start
```

Then open `http://localhost:3000`.

## Notes

- The backend proxies `A_SupplierInvoice(SupplierInvoice='...',FiscalYear='...')` with the requested `$expand` values.
- The frontend renders the top-level SAP fields, nested collection counts, and the full JSON payload.
