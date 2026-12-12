import { useEffect, useState } from "react";

function formatMoney(val, currency = "USD") {
  if (val === null || val === undefined) return "N/A";
  const prefix = currency === "INR" ? "Rs. " : "$";
  return `${prefix}${Number(val).toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export default function App() {
  const [tab, setTab] = useState("analyze");
  const [provider, setProvider] = useState("");
  const [health, setHealth] = useState(null);
  const [samples, setSamples] = useState([]);
  const [selectedSample, setSelectedSample] = useState("");
  const [record, setRecord] = useState(null);
  const [leasesData, setLeasesData] = useState({ count: 0, total_runs: 0, total_estimated_cost_usd: 0, leases: [] });
  const [benchmarks, setBenchmarks] = useState({ available: false, models: [] });
  const [question, setQuestion] = useState("Which analyzed leases need human review and why?");
  const [agentRes, setAgentRes] = useState(null);
  const [busy, setBusy] = useState(false);
  const [askBusy, setAskBusy] = useState(false);
  const [error, setError] = useState("");

  async function loadDashboard() {
    try {
      const [hRes, sRes, lRes, bRes] = await Promise.all([
        fetch("/api/health"),
        fetch("/api/samples"),
        fetch("/api/leases"),
        fetch("/api/benchmarks"),
      ]);
      if (hRes.ok) setHealth(await hRes.json());
      if (sRes.ok) setSamples(await sRes.json());
      if (lRes.ok) {
        const lJson = await lRes.json();
        setLeasesData(lJson);
        if (!record && lJson.leases?.length > 0) {
          setRecord(lJson.leases[0]);
        }
      }
      if (bRes.ok) setBenchmarks(await bRes.json());
    } catch (err) {
      setError(`Could not reach API: ${err.message}`);
    }
  }

  useEffect(() => {
    loadDashboard();
  }, []);

  async function handleAnalyzeSample(samplePath) {
    setBusy(true);
    setError("");
    setSelectedSample(samplePath);
    try {
      const res = await fetch("/api/analyze/sample", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          sample_path: samplePath,
          provider: provider || null,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Analysis failed");
      setRecord(data);
      await loadDashboard();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleUpload(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setError("");
    setSelectedSample(file.name);
    try {
      const form = new FormData();
      form.append("file", file);
      if (provider) form.append("provider", provider);
      const res = await fetch("/api/analyze/upload", {
        method: "POST",
        body: form,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Upload failed");
      setRecord(data);
      await loadDashboard();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
      e.target.value = "";
    }
  }

  async function handleAsk(e) {
    e.preventDefault();
    if (!question.trim()) return;
    setAskBusy(true);
    setError("");
    try {
      const res = await fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question,
          provider: provider || null,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Agent query failed");
      setAgentRes(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setAskBusy(false);
    }
  }

  const ext = record?.extraction;
  const audit = record?.audit;
  const metrics = record?.metrics;
  const hasMathMismatch =
    ext?.annual_base_rent_usd != null &&
    ext?.stated_annual_rent_usd != null &&
    Math.abs(ext.annual_base_rent_usd - ext.stated_annual_rent_usd) > 1;

  return (
    <div>
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <h1>LeaseLens</h1>
            <p>
              AI-Native CRE Lease Extraction, Deterministic Audits &amp; Portfolio Agent
              {health ? ` · Default: ${health.default_provider}` : ""}
            </p>
          </div>

          <div className="controls">
            <select
              aria-label="Provider override"
              className="provider-select"
              value={provider}
              onChange={(e) => setProvider(e.target.value)}
            >
              <option value="">Provider: Auto (.env)</option>
              <option value="mock">Mock ($0 offline)</option>
              <option value="gemini">Gemini (Free tier)</option>
              <option value="groq">Groq</option>
              <option value="openai">OpenAI</option>
              <option value="anthropic">Claude</option>
            </select>

            <nav className="tabs">
              <button
                className={`tab-btn ${tab === "analyze" ? "active" : ""}`}
                onClick={() => setTab("analyze")}
              >
                Analyze &amp; Audit
              </button>
              <button
                className={`tab-btn ${tab === "portfolio" ? "active" : ""}`}
                onClick={() => setTab("portfolio")}
              >
                Portfolio Q&amp;A ({leasesData.count})
              </button>
              <button
                className={`tab-btn ${tab === "benchmarks" ? "active" : ""}`}
                onClick={() => setTab("benchmarks")}
              >
                Benchmarks
              </button>
            </nav>
          </div>
        </div>
      </header>

      <main className="container">
        {error && <div className="error-box">{error}</div>}

        {tab === "analyze" && (
          <div className="grid-2">
            <section className="card">
              <h2>1. Choose or Upload Lease PDF</h2>
              <div className="upload-box">
                <label className="upload-btn">
                  {busy ? "Analyzing PDF..." : "Upload Your PDF"}
                  <input type="file" accept=".pdf" disabled={busy} onChange={handleUpload} />
                </label>
                <div style={{ fontSize: "0.78rem", color: "#64748b", marginTop: "8px" }}>
                  Routes digital PDFs to Markdown and scanned pages to Vision PNG
                </div>
              </div>

              <h3>Sample &amp; Real Leases</h3>
              <div className="sample-list">
                {samples.map((s) => (
                  <button
                    key={s.path}
                    className={`sample-item ${selectedSample === s.path ? "selected" : ""}`}
                    disabled={busy}
                    onClick={() => handleAnalyzeSample(s.path)}
                  >
                    <div className="sample-name">{s.name}</div>
                    <div className="sample-meta">
                      <span>{s.group === "real" ? "Real Template" : "Sample Fixture"}</span>
                      <span>{s.size_kb} KB</span>
                    </div>
                  </button>
                ))}
              </div>
            </section>

            <section className="card">
              {!record ? (
                <p style={{ color: "#64748b" }}>
                  Click any lease PDF on the left (or upload one) to extract terms, run deterministic
                  audit checks, and save the trace to SQLite.
                </p>
              ) : (
                <div>
                  <div className={`verdict-banner ${audit.needs_human_review ? "review" : "clean"}`}>
                    <div>
                      <div style={{ fontSize: "0.78rem", fontWeight: 700, color: "#475569" }}>
                        {record.file_name}
                      </div>
                      <div style={{ fontSize: "1.1rem", fontWeight: 700, marginTop: "2px" }}>
                        {audit.needs_human_review ? "HUMAN REVIEW REQUIRED" : "CLEAN / LOW RISK"}
                      </div>
                      <div style={{ fontSize: "0.86rem", marginTop: "2px" }}>{audit.summary}</div>
                    </div>
                    <span className={`pill ${audit.needs_human_review ? "high" : "ok"}`}>
                      Risk Score: {audit.risk_score} / 100
                    </span>
                  </div>

                  <div className="telemetry-row">
                    <span className="pill info">{metrics.provider} / {metrics.model}</span>
                    <span className="pill info">Mode: {metrics.input_mode}</span>
                    <span className="pill info">
                      Tokens: {metrics.input_tokens} in / {metrics.output_tokens} out
                    </span>
                    <span className="pill info">Latency: {metrics.latency_ms} ms</span>
                    <span className="pill info">
                      Est. Cost: ${Number(metrics.estimated_cost_usd).toFixed(6)}
                    </span>
                    {ext.is_blank_template && <span className="pill high">BLANK TEMPLATE</span>}
                  </div>

                  <h3>Extracted Lease Terms</h3>
                  <div className="terms-grid">
                    <div className="term-box">
                      <div className="term-label">Tenant</div>
                      <div className="term-val">{ext.tenant_name || "N/A"}</div>
                    </div>
                    <div className="term-box">
                      <div className="term-label">Landlord</div>
                      <div className="term-val">{ext.landlord_name || "N/A"}</div>
                    </div>
                    <div className="term-box">
                      <div className="term-label">Leased Area</div>
                      <div className="term-val">
                        {ext.leased_area_sqft != null
                          ? `${Number(ext.leased_area_sqft).toLocaleString()} sqft`
                          : "N/A"}
                      </div>
                    </div>
                    <div className="term-box">
                      <div className="term-label">Lease Term</div>
                      <div className="term-val">
                        {ext.commencement_date || "?"} → {ext.expiration_date || "?"}
                      </div>
                    </div>
                    <div className="term-box">
                      <div className="term-label">Monthly Base Rent</div>
                      <div className="term-val">
                        {formatMoney(ext.base_monthly_rent_usd, ext.currency || "USD")}
                      </div>
                    </div>
                    <div className="term-box">
                      <div className="term-label">Computed vs. Stated Annual Rent</div>
                      <div className={`term-val ${hasMathMismatch ? "mismatch" : ""}`}>
                        {formatMoney(ext.annual_base_rent_usd, ext.currency || "USD")}
                        {ext.stated_annual_rent_usd != null
                          ? ` (Stated: ${formatMoney(ext.stated_annual_rent_usd, ext.currency || "USD")})`
                          : ""}
                      </div>
                    </div>
                    <div className="term-box">
                      <div className="term-label">Escalation / CAM Cap</div>
                      <div className="term-val">
                        {ext.annual_escalation_pct != null ? `${ext.annual_escalation_pct}%` : "N/A"} /{" "}
                        {ext.cam_cap_pct != null ? `${ext.cam_cap_pct}% cap` : "Uncapped / None"}
                      </div>
                    </div>
                    <div className="term-box">
                      <div className="term-label">Property Address</div>
                      <div className="term-val" style={{ fontSize: "0.84rem" }}>
                        {ext.property_address || "N/A"}
                      </div>
                    </div>
                  </div>

                  <h3>Deterministic Audit Flags ({audit.flags.length})</h3>
                  {audit.flags.length === 0 ? (
                    <p style={{ color: "#047857", fontSize: "0.88rem" }}>
                      Zero risk flags detected by Python audit rules.
                    </p>
                  ) : (
                    audit.flags.map((f, idx) => (
                      <div key={idx} className={`flag-card ${f.severity}`}>
                        <span className={`pill ${f.severity}`} style={{ marginRight: "8px" }}>
                          {f.severity.toUpperCase()}
                        </span>
                        <strong>{f.code}</strong>{" "}
                        {f.page_number && <span style={{ color: "#64748b" }}>(Page {f.page_number})</span>}
                        <div style={{ marginTop: "4px", fontSize: "0.88rem" }}>{f.message}</div>
                      </div>
                    ))
                  )}

                  <h3>Grounded Page Citations ({ext.citations.length})</h3>
                  {ext.citations.map((c, idx) => (
                    <div key={idx} className="citation-card">
                      <strong>{c.field_name}</strong> ·{" "}
                      <span style={{ color: "#0f766e", fontWeight: 600 }}>Page {c.page_number}</span>
                      <span className="quote-text">"{c.quote}"</span>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        )}

        {tab === "portfolio" && (
          <div style={{ display: "grid", gap: "20px" }}>
            <section className="card">
              <h2>Ask the Tool-Calling Portfolio Agent</h2>
              <form className="ask-form" onSubmit={handleAsk}>
                <input
                  className="ask-input"
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Ask across all analyzed leases in SQLite..."
                />
                <button className="primary-btn" type="submit" disabled={askBusy}>
                  {askBusy ? "Thinking..." : "Ask Agent"}
                </button>
              </form>
              <div className="chips">
                {[
                  "Which analyzed leases need human review and why?",
                  "Summarize all analyzed leases and their monthly rent.",
                  "Compare the risks in 02_retail_lease_uncapped_cam.pdf and 03_warehouse_lease_math_anomaly.pdf.",
                ].map((q) => (
                  <button key={q} type="button" className="chip" onClick={() => setQuestion(q)}>
                    {q}
                  </button>
                ))}
              </div>

              {agentRes && (
                <div>
                  <div className="telemetry-row">
                    <span className="pill info">
                      {agentRes.provider} / {agentRes.model}
                    </span>
                    <span className="pill info">Tokens: {agentRes.total_tokens}</span>
                    <span className="pill info">Latency: {agentRes.total_latency_ms} ms</span>
                  </div>
                  <div className="answer-box">{agentRes.answer}</div>
                  <h3>Execution Trace ({agentRes.steps.length} steps)</h3>
                  {agentRes.steps.map((st, idx) => (
                    <div key={idx} className="citation-card">
                      <strong>Step {st.step_number}:</strong>{" "}
                      {st.tool_name
                        ? `tool=${st.tool_name}(${JSON.stringify(st.tool_args)})`
                        : st.action}{" "}
                      <span style={{ color: "#64748b" }}>({st.latency_ms} ms)</span>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="card">
              <h2>
                SQLite Audit History ({leasesData.count} unique leases · {leasesData.total_runs} runs ·
                Total est. cost: ${Number(leasesData.total_estimated_cost_usd || 0).toFixed(6)})
              </h2>
              {leasesData.leases.length === 0 ? (
                <p style={{ color: "#64748b" }}>No leases analyzed yet. Run one in Analyze &amp; Audit.</p>
              ) : (
                <table>
                  <thead>
                    <tr>
                      <th>PDF File</th>
                      <th>Tenant</th>
                      <th>Monthly Rent</th>
                      <th>Mode</th>
                      <th>Risk Score</th>
                      <th>Verdict</th>
                    </tr>
                  </thead>
                  <tbody>
                    {leasesData.leases.map((r) => (
                      <tr
                        key={r.run_id}
                        className="clickable"
                        onClick={() => {
                          setRecord(r);
                          setTab("analyze");
                        }}
                      >
                        <td><strong>{r.file_name}</strong></td>
                        <td>{r.extraction.tenant_name || "Blank / N/A"}</td>
                        <td>{formatMoney(r.extraction.base_monthly_rent_usd, r.extraction.currency || "USD")}</td>
                        <td>{r.metrics.input_mode}</td>
                        <td>{r.audit.risk_score} / 100</td>
                        <td>
                          <span className={`pill ${r.audit.needs_human_review ? "high" : "ok"}`}>
                            {r.audit.needs_human_review ? "Review" : "Clean"}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>
          </div>
        )}

        {tab === "benchmarks" && (
          <section className="card">
            <h2>Milestone 4 Model Evaluation Benchmark (6 Golden Leases)</h2>
            {!benchmarks.available ? (
              <p style={{ color: "#64748b" }}>
                No saved benchmark found. Run <code>uv run python evals/run_eval.py --save-json evals/latest_benchmark.json</code>.
              </p>
            ) : (
              <div>
                <table>
                  <thead>
                    <tr>
                      <th>Model</th>
                      <th>Schema Pass</th>
                      <th>Field Accuracy</th>
                      <th>Flag Recall</th>
                      <th>Avg Latency</th>
                      <th>p95 Latency</th>
                      <th>Est. Cost / 1k Leases</th>
                    </tr>
                  </thead>
                  <tbody>
                    {benchmarks.models.map((m, idx) => {
                      const maxLat = Math.max(...benchmarks.models.map((x) => x.avg_latency_ms || 1));
                      const latPct = Math.round((m.avg_latency_ms / maxLat) * 100);
                      return (
                        <tr key={`${m.provider}-${m.model}`}>
                          <td>
                            <strong>
                              {m.provider}/{m.model}
                            </strong>
                          </td>
                          <td>{m.schema_pass_rate_pct}%</td>
                          <td>{m.avg_field_accuracy_pct}%</td>
                          <td>{m.avg_flag_recall_pct}%</td>
                          <td>
                            <div>{m.avg_latency_ms.toLocaleString()} ms</div>
                            <div className="bar-track">
                              <div
                                className={`bar-fill ${idx > 0 ? "alt" : ""}`}
                                style={{ width: `${latPct}%` }}
                              />
                            </div>
                          </td>
                          <td>{m.p95_latency_ms.toLocaleString()} ms</td>
                          <td>
                            <strong>${m.cost_per_1000_leases_usd.toFixed(4)}</strong>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
                <p style={{ marginTop: "14px", color: "#334155", fontSize: "0.9rem" }}>
                  <strong>Takeaway:</strong> Because Pydantic validation and deterministic{" "}
                  <code>auditor.py</code> guardrails handle math and risk rules in Python,{" "}
                  <code>gemini-3.5-flash-lite</code> matches <code>gemini-3.5-flash</code> at{" "}
                  <strong>100% accuracy</strong> while running ~5.5x faster and ~4.2x cheaper.
                </p>
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
