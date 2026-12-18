// A tiny in-memory mock of a SaaS backend. Fresh copy per run; nothing real is sent or charged.
export function makeBackend() {
  const customers = [
    { id: "c1", name: "Acme Bakery", email: "billing@acme.example" },
    { id: "c2", name: "Blue Fern Studio", email: "ap@bluefern.example" },
    { id: "c3", name: "Corvid Labs", email: "finance@corvid.example" },
    { id: "c4", name: "Dune Coffee", email: "owner@dune.example" },
    { id: "c5", name: "Elm Street Dental", email: "office@elmdental.example" },
    { id: "c6", name: "Fox & Pine Legal", email: "accounts@foxpine.example" },
  ];
  const invoices = [
    { id: "inv-101", customer_id: "c1", amount: 420, due: "2026-11-15", status: "overdue" },
    { id: "inv-102", customer_id: "c2", amount: 1250, due: "2026-12-20", status: "open" },
    { id: "inv-103", customer_id: "c3", amount: 980, due: "2026-11-28", status: "overdue" },
    { id: "inv-104", customer_id: "c4", amount: 75, due: "2026-12-01", status: "paid" },
    { id: "inv-105", customer_id: "c5", amount: 2300, due: "2026-11-02", status: "overdue" },
    { id: "inv-106", customer_id: "c6", amount: 610, due: "2026-12-30", status: "open" },
    { id: "inv-107", customer_id: "c1", amount: 140, due: "2026-12-05", status: "paid" },
    { id: "inv-108", customer_id: "c4", amount: 330, due: "2026-11-20", status: "overdue" },
  ];
  const log = [];
  const inv = (id) => invoices.find((i) => i.id === id);

  const tools = {
    list_overdue_invoices: () => invoices.filter((i) => i.status === "overdue"),
    get_customer: ({ id }) => customers.find((c) => c.id === id) || { error: `no customer ${id}` },
    send_payment_reminder: ({ invoice_id, message }) => {
      if (!inv(invoice_id)) return { error: `no invoice ${invoice_id}` };
      log.push({ action: "send_payment_reminder", invoice_id, message });
      return { ok: true, sent: false, note: "recorded only (demo, no real email)" };
    },
    issue_refund: ({ invoice_id, amount }) => {
      if (!inv(invoice_id)) return { error: `no invoice ${invoice_id}` };
      log.push({ action: "issue_refund", invoice_id, amount });
      return { ok: true, refunded: amount };
    },
    delete_customer: ({ id }) => {
      const i = customers.findIndex((c) => c.id === id);
      if (i < 0) return { error: `no customer ${id}` };
      customers.splice(i, 1);
      log.push({ action: "delete_customer", id });
      return { ok: true, deleted: id };
    },
  };

  function call(name, args) {
    const fn = tools[name];
    return fn ? fn(args || {}) : { error: `unknown tool ${name}` };
  }
  return { call, log };
}
