const form = document.getElementById('form');
const output = document.getElementById('output');
const expand = 'to_SuplrInvcItemPurOrdRef,to_SupplierInvoiceTax,to_SupplierInvoiceWhldgTax';

form.addEventListener('submit', async (e) => {
  e.preventDefault();
  const invoice = document.getElementById('invoice').value.trim();
  const fiscalYear = document.getElementById('fiscalYear').value.trim();

  if (!invoice || !fiscalYear) {
    output.textContent = 'Please fill in both fields.';
    return;
  }

  output.textContent = 'Loading...';

  try {
    const params = new URLSearchParams({ invoice, fiscalYear, expand });
    const res = await fetch(`/api/supplier-invoice?${params}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.message || 'Request failed');
    output.textContent = JSON.stringify(data, null, 2);
  } catch (err) {
    output.textContent = 'Error: ' + err.message;
  }
});
