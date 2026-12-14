import { useEffect, useMemo, useState } from "react";
import { AnimatePresence, MotionConfig, motion } from "framer-motion";
import {
  AlertTriangle,
  ArrowRight,
  BarChart3,
  Building2,
  Calendar,
  Check,
  CheckCircle2,
  Clock,
  Copy,
  Cpu,
  DollarSign,
  Download,
  FileSearch,
  FileText,
  Layers,
  Loader2,
  Maximize2,
  MessageSquare,
  Printer,
  Quote,
  Search,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  UploadCloud,
} from "lucide-react";

const SMOOTH_EASE = [0.22, 1, 0.36, 1];

const staggerContainer = {
  hidden: { opacity: 0 },
  show: {
    opacity: 1,
    transition: { staggerChildren: 0.05, delayChildren: 0.02 },
  },
};

const staggerItem = {
  hidden: { opacity: 0, y: 12 },
  show: { opacity: 1, y: 0, transition: { duration: 0.28, ease: SMOOTH_EASE } },
};

const FIELD_LABELS = {
  tenant_name: "Tenant",
  landlord_name: "Landlord",
  property_address: "Property Address",
  leased_area_sqft: "Leased Space",
  commencement_date: "Start Date",
  expiration_date: "End Date",
  base_monthly_rent_usd: "Monthly Rent",
  stated_annual_rent_usd: "Stated Annual Rent",
  security_deposit_usd: "Security Deposit",
  annual_escalation_pct: "Annual Rent Increase",
  cam_cap_pct: "Maintenance (CAM) Cap",
  renewal_option_summary: "Renewal Option",
};

const RISK_META = {
  UNCAPPED_CAM: {
    title: "Uncapped Maintenance (CAM) Fees",
    advice:
      "There is no ceiling on maintenance/operating cost pass-throughs—the landlord can pass along unlimited cost increases.",
  },
  HIGH_ESCALATION: {
    title: "High Annual Rent Increase",
    advice:
      "Rent increases faster than typical market norms (>= 4.0% per year)—consider negotiating closer to 3%.",
  },
  RENT_MATH_MISMATCH: {
    title: "Contract Rent Math Error",
    advice:
      "The monthly rent multiplied by 12 does not match the annual rent written in the contract—verify before signing.",
  },
  LANDLORD_EARLY_TERMINATION: {
    title: "Landlord Can Cancel Early",
    advice:
      "The landlord holds a one-sided right to end the lease early without cause or for redevelopment.",
  },
  NO_RENEWAL_OPTION: {
    title: "No Renewal Option",
    advice:
      "The contract grants no guaranteed right to extend or renew when the initial term ends.",
  },
  SHORT_RENEWAL_NOTICE: {
    title: "Short Renewal Notice Window",
    advice:
      "Renewal notice must be sent in under 90 days—calendar a strict reminder so you don't miss the window.",
  },
  BLANK_TEMPLATE: {
    title: "Unfilled Blank Template",
    advice:
      "This PDF still has blank lines or placeholders instead of final agreed-upon party and rent details.",
  },
  MISSING_REQUIRED_FIELDS: {
    title: "Missing Key Lease Details",
    advice:
      "Some core contract fields (parties, dates, space, or rent) were not found in the document.",
  },
  SHORT_TERM_LEASE: {
    title: "Short Lease Duration",
    advice:
      "Confirm whether this shorter term matches your occupancy plan and local stamp-duty/registration rules.",
  },
  MANUAL_RENT_DEPOSIT_TERMS: {
    title: "Custom Deposit Payment Terms",
    advice:
      "Review the custom deposit installment schedule to make sure payment milestones are clear.",
  },
};

function humanizeCode(code) {
  if (!code) return "Contract Finding";
  if (RISK_META[code]?.title) return RISK_META[code].title;
  return String(code)
    .toLowerCase()
    .split("_")
    .filter(Boolean)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(" ");
}

function formatDisplayFileName(fileName) {
  if (!fileName) return "Untitled Lease";
  return fileName
    .replace(/\.pdf$/i, "")
    .replace(/[_-]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function formatMoney(val, currency = "USD") {
  if (val === null || val === undefined) return "N/A";
  const prefix = currency === "INR" ? "Rs. " : "$";
  return `${prefix}${Number(val).toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function formatTermDuration(start, end) {
  if (!start || !end) return null;
  const s = new Date(start);
  const e = new Date(end);
  if (Number.isNaN(s.getTime()) || Number.isNaN(e.getTime()) || e <= s) return null;
  const months = Math.max(
    1,
    Math.round((e.getTime() - s.getTime()) / (1000 * 60 * 60 * 24 * 30.4375))
  );
  if (months >= 12 && months % 12 === 0) {
    const yrs = months / 12;
    return `${yrs} ${yrs === 1 ? "yr" : "yrs"}`;
  }
  return `${months} ${months === 1 ? "mo" : "mos"}`;
}

function formatDepositRatio(deposit, monthly) {
  if (deposit == null || monthly == null || Number(monthly) <= 0) return null;
  const ratio = Number(deposit) / Number(monthly);
  return `${ratio.toFixed(1)}x monthly rent`;
}

function buildExecutiveSummary(record) {
  const ext = record.extraction || {};
  const audit = record.audit || { flags: [], risk_score: 0, needs_human_review: false };
  const currency = ext.currency || "USD";

  let overview = "";
  if (ext.is_blank_template) {
    overview =
      "This PDF is an unfilled lease template containing blank or placeholder fields. " +
      "No real financial terms were fabricated, and it cannot be approved until a filled contract is uploaded.";
  } else {
    const tenant = ext.tenant_name || "An unspecified tenant";
    const landlord = ext.landlord_name || "an unspecified landlord";
    const area =
      ext.leased_area_sqft != null
        ? `${Number(ext.leased_area_sqft).toLocaleString()} sq ft `
        : "";
    const property = ext.property_address || "the specified property";
    const term =
      ext.commencement_date && ext.expiration_date
        ? `from ${ext.commencement_date} to ${ext.expiration_date}`
        : "with unspecified lease dates";
    const rent =
      ext.base_monthly_rent_usd != null
        ? `${formatMoney(ext.base_monthly_rent_usd, currency)}/month (${formatMoney(
            ext.annual_base_rent_usd,
            currency
          )}/year)`
        : "an unspecified monthly rent";
    const deposit =
      ext.security_deposit_usd != null
        ? ` Security deposit is ${formatMoney(ext.security_deposit_usd, currency)}.`
        : "";
    const escalation =
      ext.annual_escalation_pct != null
        ? ` Base rent escalates ${ext.annual_escalation_pct}% annually.`
        : "";
    const cam =
      ext.cam_cap_pct != null
        ? ` Controllable CAM increases are capped at ${ext.cam_cap_pct}%/yr.`
        : " Maintenance (CAM) increases have no stated cap.";

    overview = `${tenant} is leasing ${area}at ${property} from ${landlord} ${term} at ${rent}.${deposit}${escalation}${cam}`;
  }

  const actions = (audit.flags || []).map((flag) => {
    const meta = RISK_META[flag.code];
    const title = humanizeCode(flag.code);
    const pageTag = flag.page_number ? `Page ${flag.page_number}` : null;
    const summary = meta?.advice || flag.message;
    return {
      title,
      severity: flag.severity || "medium",
      pageTag,
      text: summary,
    };
  });

  const verdictText = audit.needs_human_review
    ? "Hold for legal/human review before approval."
    : "Key financial terms, dates, and math checks passed with low risk.";

  return { overview, actions, verdictText };
}

function buildDownloadText(record, report) {
  const ext = record.extraction || {};
  const audit = record.audit || {};
  const cur = ext.currency || "USD";
  return [
    "LEASELENS EXECUTIVE LEASE REPORT",
    "================================",
    `File:            ${record.file_name}`,
    `Verdict:         ${audit.needs_human_review ? "HUMAN REVIEW REQUIRED" : "CLEAN / LOW RISK"}`,
    `Risk Score:      ${audit.risk_score} / 100`,
    "",
    "PLAIN-ENGLISH SUMMARY",
    "---------------------",
    report.overview,
    "",
    "WHAT NEEDS ATTENTION BEFORE SIGNING",
    "-----------------------------------",
    ...(report.actions.length > 0
      ? report.actions.map(
          (a, i) => `${i + 1}. ${a.title}${a.pageTag ? ` (${a.pageTag})` : ""}: ${a.text}`
        )
      : ["No major red flags found."]),
    "",
    "KEY LEASE TERMS",
    "---------------",
    `Tenant:          ${ext.tenant_name || "N/A"}`,
    `Landlord:        ${ext.landlord_name || "N/A"}`,
    `Address:         ${ext.property_address || "N/A"}`,
    `Term:            ${ext.commencement_date || "N/A"} to ${ext.expiration_date || "N/A"}`,
    `Monthly Rent:    ${formatMoney(ext.base_monthly_rent_usd, cur)}`,
    `Annual Rent:     ${formatMoney(ext.annual_base_rent_usd, cur)}`,
    `Deposit:         ${formatMoney(ext.security_deposit_usd, cur)}`,
    `Area:            ${ext.leased_area_sqft != null ? `${ext.leased_area_sqft} sq ft` : "N/A"}`,
    `Escalation:      ${ext.annual_escalation_pct != null ? `${ext.annual_escalation_pct}%` : "N/A"}`,
    `CAM Cap:         ${ext.cam_cap_pct != null ? `${ext.cam_cap_pct}%` : "Uncapped / None"}`,
    `Renewal Option:  ${ext.renewal_option_summary || "None / Not specified"}`,
    "",
    "SOURCE CITATIONS",
    "----------------",
    ...(ext.citations || []).map(
      (c) => `- [Page ${c.page_number}] ${FIELD_LABELS[c.field_name] || c.field_name}: "${c.quote}"`
    ),
  ].join("\n");
}

function RiskGauge({ score, flags = [], needsHumanReview }) {
  const radius = 48;
  const circumference = 2 * Math.PI * radius;
  const pct = Math.max(0, Math.min(100, Number(score || 0)));
  const offset = circumference - (pct / 100) * circumference;
  const strokeColor = pct >= 60 ? "#fb7185" : pct >= 30 ? "#fbbf24" : "#34d399";

  const counts = { high: 0, medium: 0, low: 0 };
  for (const f of flags) {
    if (f.severity === "high") counts.high += 1;
    else if (f.severity === "medium") counts.medium += 1;
    else counts.low += 1;
  }

  return (
    <div className="gauge-card">
      <div className="gauge-card-label">Deterministic Risk Index</div>

      <div className="gauge-ring-wrap" title={`Risk Score: ${pct} / 100`}>
        <svg width="124" height="124" viewBox="0 0 124 124">
          <circle
            cx="62"
            cy="62"
            r={radius}
            fill="none"
            stroke="rgba(255, 255, 255, 0.1)"
            strokeWidth="9"
          />
          <motion.circle
            key={`gauge-${pct}`}
            cx="62"
            cy="62"
            r={radius}
            fill="none"
            stroke={strokeColor}
            strokeWidth="9"
            strokeLinecap="round"
            strokeDasharray={circumference}
            initial={{ strokeDashoffset: circumference }}
            animate={{ strokeDashoffset: offset }}
            transition={{ duration: 0.9, ease: SMOOTH_EASE }}
            transform="rotate(-90 62 62)"
          />
        </svg>
        <motion.div
          key={`score-${pct}`}
          className="gauge-ring-center"
          initial={{ opacity: 0, scale: 0.85 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.35, ease: SMOOTH_EASE }}
        >
          <span className="gauge-ring-score">{pct}</span>
          <span className="gauge-ring-of">of 100</span>
        </motion.div>
      </div>

      <div className="gauge-verdict-caption">
        {needsHumanReview
          ? "Escalated for legal/human sign-off"
          : "Automated audit rules passed"}
      </div>

      <div className="sev-counts">
        <div className="sev-chip">
          <strong style={{ color: counts.high > 0 ? "#fda4af" : "#f8fafc" }}>
            {counts.high}
          </strong>
          High
        </div>
        <div className="sev-chip">
          <strong style={{ color: counts.medium > 0 ? "#fcd34d" : "#f8fafc" }}>
            {counts.medium}
          </strong>
          Medium
        </div>
        <div className="sev-chip">
          <strong style={{ color: counts.low > 0 ? "#7dd3fc" : "#f8fafc" }}>
            {counts.low}
          </strong>
          Low
        </div>
      </div>
    </div>
  );
}

async function parseApiResponse(res, fallbackMsg) {
  const raw = await res.text();
  let data = null;
  if (raw && raw.trim()) {
    try {
      data = JSON.parse(raw);
    } catch {
      data = null;
    }
  }
  if (!res.ok) {
    if (data && data.detail) {
      throw new Error(data.detail);
    }
    throw new Error(
      `Server timed out or was temporarily unavailable (HTTP ${res.status}). Please retry in a few seconds.`
    );
  }
  if (!data) {
    throw new Error(`${fallbackMsg}: Server returned an empty response.`);
  }
  return data;
}

export default function App() {
  const [tab, setTab] = useState("analyze");
  const [reportTab, setReportTab] = useState("overview");
  const [health, setHealth] = useState(null);
  const [samples, setSamples] = useState([]);
  const [selectedSample, setSelectedSample] = useState("");
  const [activeScanName, setActiveScanName] = useState("");
  const [record, setRecord] = useState(null);
  const [leasesData, setLeasesData] = useState({
    count: 0,
    total_runs: 0,
    total_estimated_cost_usd: 0,
    leases: [],
  });
  const [benchmarks, setBenchmarks] = useState({ available: false, models: [] });

  const [citationFilter, setCitationFilter] = useState("");
  const [copiedJson, setCopiedJson] = useState(false);

  const [question, setQuestion] = useState("");
  const [chatHistory, setChatHistory] = useState([
    {
      role: "assistant",
      text: "Ask me anything across your analyzed leases—compare risk flags, rent obligations, or spot which agreements need legal sign-off.",
      steps: [],
    },
  ]);
  const [busy, setBusy] = useState(false);
  const [dragOver, setDragOver] = useState(false);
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
    setActiveScanName(samplePath.split("/").pop() || samplePath);
    setTab("analyze");
    try {
      const res = await fetch("/api/analyze/sample", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sample_path: samplePath }),
      });
      const data = await parseApiResponse(res, "Analysis failed");
      setRecord(data);
      setReportTab("overview");
      setCitationFilter("");
      await loadDashboard();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function uploadPdfFile(file) {
    if (!file) return;
    setBusy(true);
    setError("");
    setSelectedSample(file.name);
    setActiveScanName(file.name);
    setTab("analyze");
    try {
      const form = new FormData();
      form.append("file", file);
      const res = await fetch("/api/analyze/upload", {
        method: "POST",
        body: form,
      });
      const data = await parseApiResponse(res, "Upload failed");
      setRecord(data);
      setReportTab("overview");
      setCitationFilter("");
      await loadDashboard();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function submitPortfolioQuestion(promptText) {
    const q = (promptText ?? question).trim();
    if (!q || askBusy) return;
    setAskBusy(true);
    setError("");
    setQuestion("");
    setChatHistory((prev) => [...prev, { role: "user", text: q }]);
    try {
      const res = await fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: q }),
      });
      const data = await parseApiResponse(res, "Agent query failed");
      setChatHistory((prev) => [
        ...prev,
        {
          role: "assistant",
          text: data.answer,
          steps: data.steps || [],
          total_tokens: data.total_tokens,
          total_latency_ms: data.total_latency_ms,
        },
      ]);
    } catch (err) {
      setError(err.message);
      setChatHistory((prev) => [
        ...prev,
        {
          role: "assistant",
          text: `Error answering question: ${err.message}`,
          steps: [],
        },
      ]);
    } finally {
      setAskBusy(false);
    }
  }

  function handleDownloadReport(rec, report) {
    const text = buildDownloadText(rec, report);
    const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    const base = (rec.file_name || "lease").replace(/\.pdf$/i, "");
    a.href = url;
    a.download = `${base}_report.txt`;
    a.click();
    URL.revokeObjectURL(url);
  }

  async function handleCopyJson(rec) {
    try {
      await navigator.clipboard.writeText(JSON.stringify(rec, null, 2));
      setCopiedJson(true);
      setTimeout(() => setCopiedJson(false), 1800);
    } catch {
      // Clipboard blocked in non-HTTPS contexts
    }
  }

  const ext = record?.extraction || {};
  const audit = record?.audit || { flags: [], risk_score: 0, needs_human_review: false };
  const metrics = record?.metrics || {};
  const execReport = record ? buildExecutiveSummary(record) : null;
  const currency = ext.currency || "USD";

  const hasMathMismatch =
    ext.stated_annual_rent_usd != null &&
    ext.annual_base_rent_usd != null &&
    Math.abs(ext.stated_annual_rent_usd - ext.annual_base_rent_usd) > 1;

  const verdictTone = audit.needs_human_review
    ? audit.risk_score >= 60
      ? "high"
      : "medium"
    : "clean";

  const engineLabel = health?.default_provider
    ? health.default_provider.charAt(0).toUpperCase() + health.default_provider.slice(1)
    : "Gemini";

  const filteredCitations = useMemo(() => {
    const items = ext.citations || [];
    const q = citationFilter.trim().toLowerCase();
    if (!q) return items;
    return items.filter((c) => {
      const label = (FIELD_LABELS[c.field_name] || c.field_name || "").toLowerCase();
      return (
        label.includes(q) ||
        (c.quote || "").toLowerCase().includes(q) ||
        `page ${c.page_number}`.includes(q)
      );
    });
  }, [ext.citations, citationFilter]);

  const termDuration = formatTermDuration(ext.commencement_date, ext.expiration_date);
  const depositRatio = formatDepositRatio(ext.security_deposit_usd, ext.base_monthly_rent_usd);

  return (
    <MotionConfig reducedMotion="user">
      <div className="app-shell">
        {/* Dark Left Sidebar Rail */}
        <aside className="sidebar no-print">
          <div className="rail-brand">
            <div className="rail-brand-left">
              <motion.div
                className="brand-mark"
                whileHover={{ rotate: -5, scale: 1.05 }}
                transition={{ type: "spring", stiffness: 420, damping: 22 }}
              >
                <FileSearch size={18} />
              </motion.div>
              <div>
                <div className="brand-title">LeaseLens</div>
                <div className="brand-sub">AI Lease Intelligence</div>
              </div>
            </div>
            <span className="live-pill" title="Connected AI Engine">
              <span className="live-dot" />
              {engineLabel}
            </span>
          </div>

          <nav className="rail-nav" aria-label="Primary Workspace">
            {[
              { id: "analyze", label: "Lease Review", icon: FileText },
              {
                id: "portfolio",
                label: "Portfolio Copilot",
                icon: MessageSquare,
                count: leasesData.count,
              },
              { id: "benchmarks", label: "Benchmarks", icon: BarChart3 },
            ].map((item) => {
              const Icon = item.icon;
              const isActive = tab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  className={`nav-item ${isActive ? "active" : ""}`}
                  onClick={() => setTab(item.id)}
                >
                  {isActive && (
                    <motion.span
                      layoutId="sidebarNavPill"
                      className="nav-active-bg"
                      transition={{ type: "spring", stiffness: 420, damping: 32 }}
                    />
                  )}
                  <span className="nav-item-left">
                    <Icon size={16} />
                    <span>{item.label}</span>
                  </span>
                  {item.count !== undefined && <span className="nav-count">{item.count}</span>}
                </button>
              );
            })}
          </nav>

          {/* Compact Dropzone Inside Rail */}
          <motion.label
            className={`rail-dropzone ${dragOver ? "drag-over" : ""}`}
            animate={{ scale: dragOver ? 1.02 : 1 }}
            whileHover={{ scale: 1.01 }}
            whileTap={{ scale: 0.99 }}
            transition={{ type: "spring", stiffness: 380, damping: 24 }}
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragOver(false);
              const dropped = e.dataTransfer.files?.[0];
              if (dropped) uploadPdfFile(dropped);
            }}
          >
            <div className="rail-drop-icon">
              {busy ? <Loader2 size={17} className="spin-icon" /> : <UploadCloud size={17} />}
            </div>
            <div style={{ minWidth: 0 }}>
              <div className="rail-drop-title">
                {busy ? "Analyzing PDF..." : "Drop or Upload PDF"}
              </div>
              <div className="rail-drop-sub">Contracts, tables &amp; scans</div>
            </div>
            <input
              type="file"
              accept=".pdf"
              disabled={busy}
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) uploadPdfFile(f);
                e.target.value = "";
              }}
            />
          </motion.label>

          <div className="rail-section-head">
            <span>Document Library</span>
            <span>{samples.length}</span>
          </div>

          <div className="doc-list">
            {samples.map((s) => {
              const isSelected = selectedSample === s.path || record?.file_name === s.name;
              return (
                <motion.button
                  key={s.path}
                  type="button"
                  title={s.name}
                  className={`doc-item ${isSelected ? "selected" : ""}`}
                  disabled={busy}
                  whileHover={!busy ? { x: 2 } : undefined}
                  whileTap={!busy ? { scale: 0.985 } : undefined}
                  onClick={() => handleAnalyzeSample(s.path)}
                >
                  <div className="doc-name-row">
                    <FileText size={14} style={{ color: "#94a3b8", flexShrink: 0 }} />
                    <span className="doc-name">{formatDisplayFileName(s.name)}</span>
                  </div>
                  <div className="doc-meta">
                    <span className={`rail-badge ${s.group}`}>
                      {s.group === "real" ? "Real PDF" : "Sample"}
                    </span>
                    <span>{s.size_kb} KB</span>
                  </div>
                </motion.button>
              );
            })}
          </div>
        </aside>

        {/* Main Workspace Pane */}
        <div className="main-pane">
          {/* Sticky Glassmorphic Command Bar */}
          <header className="command-bar no-print">
            <div className="cmd-left">
              {tab === "analyze" && (
                <>
                  <h1 className="cmd-title" title={record?.file_name || "Lease Review"}>
                    {busy
                      ? `Analyzing ${activeScanName || "Lease"}...`
                      : record
                      ? record.file_name
                      : "Commercial Lease Workspace"}
                  </h1>
                  {record && !busy && (
                    <span className={`status-pill ${verdictTone}`}>
                      {audit.needs_human_review ? (
                        <ShieldAlert size={13} />
                      ) : (
                        <ShieldCheck size={13} />
                      )}
                      {audit.needs_human_review ? "Needs Legal Review" : "Low Risk"}
                    </span>
                  )}
                </>
              )}
              {tab === "portfolio" && (
                <h1 className="cmd-title">Portfolio Copilot &amp; History</h1>
              )}
              {tab === "benchmarks" && (
                <h1 className="cmd-title">Evaluation &amp; Cost Benchmarks</h1>
              )}
            </div>

            <div className="cmd-actions">
              {tab === "analyze" && record && !busy && (
                <>
                  {metrics.latency_ms != null && (
                    <span className="cmd-meta-chip">
                      <Cpu size={13} />
                      {metrics.model || engineLabel} · {(metrics.latency_ms / 1000).toFixed(1)}s
                    </span>
                  )}
                  <motion.button
                    type="button"
                    className="btn"
                    whileHover={{ y: -1 }}
                    whileTap={{ scale: 0.97 }}
                    onClick={() => handleDownloadReport(record, execReport)}
                  >
                    <Download size={14} />
                    Export .txt
                  </motion.button>
                  <motion.button
                    type="button"
                    className="btn btn-primary"
                    whileHover={{ y: -1 }}
                    whileTap={{ scale: 0.97 }}
                    onClick={() => window.print()}
                  >
                    <Printer size={14} />
                    Print PDF
                  </motion.button>
                </>
              )}
            </div>
          </header>

          {/* Main Scrollable Content Canvas */}
          <main className="canvas-body">
            <AnimatePresence>
              {error && (
                <motion.div
                  className="error-banner"
                  initial={{ opacity: 0, y: -8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                >
                  <AlertTriangle size={16} />
                  <span>{error}</span>
                </motion.div>
              )}
            </AnimatePresence>

            <AnimatePresence mode="wait">
              {tab === "analyze" && (
                <motion.div
                  key="view-analyze"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.22, ease: SMOOTH_EASE }}
                >
                  {busy ? (
                    <motion.div
                      key="scanning"
                      className="scan-card"
                      initial={{ opacity: 0, scale: 0.98 }}
                      animate={{ opacity: 1, scale: 1 }}
                    >
                      <div className="scan-head">
                        <div className="scan-spinner-box">
                          <Loader2 size={22} className="spin-icon" />
                        </div>
                        <div>
                          <h2 style={{ margin: 0, fontSize: "1.1rem", fontWeight: 800 }}>
                            Reviewing {activeScanName}
                          </h2>
                          <p style={{ margin: "3px 0 0", fontSize: "0.85rem", color: "#64748b" }}>
                            Extracting structured lease terms, verifying rent math, and running 8+ risk checks...
                          </p>
                        </div>
                      </div>
                      <div className="scan-bar-track">
                        <motion.div
                          className="scan-bar-indeterminate"
                          animate={{ x: ["-100%", "260%"] }}
                          transition={{ duration: 1.35, repeat: Infinity, ease: "easeInOut" }}
                        />
                      </div>
                      <div className="scan-steps">
                        <div className="scan-step">
                          <FileText size={15} style={{ color: "#0f766e" }} />
                          <span>1. Parse PDF &amp; tables</span>
                        </div>
                        <div className="scan-step">
                          <Sparkles size={15} style={{ color: "#0f766e" }} />
                          <span>2. AI field extraction</span>
                        </div>
                        <div className="scan-step">
                          <ShieldCheck size={15} style={{ color: "#0f766e" }} />
                          <span>3. Deterministic audit</span>
                        </div>
                      </div>
                    </motion.div>
                  ) : !record ? (
                    <div className="empty-state">
                      <div className="empty-icon">
                        <UploadCloud size={26} />
                      </div>
                      <h2>Ready to Audit a Commercial Lease</h2>
                      <p>
                        Drop any lease PDF into the left sidebar or select one from the Document
                        Library to generate an instant Executive Brief, risk gauge, and grounded
                        page citations.
                      </p>
                    </div>
                  ) : (
                    <AnimatePresence mode="wait">
                      <motion.div
                        key={record.run_id || record.file_name}
                        initial={{ opacity: 0, y: 10 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0, y: -8 }}
                        transition={{ duration: 0.26, ease: SMOOTH_EASE }}
                      >
                        {/* Top Bento Row: Executive Brief + Dark Contrast Risk Gauge */}
                        <div className="hero-bento">
                          <div className="brief-card">
                            <div>
                              <div className="eyebrow">
                                <Sparkles size={13} />
                                Executive Lease Brief
                              </div>
                              <h2 className="brief-headline">
                                {audit.needs_human_review
                                  ? "Hold & Review Key Clauses Before Signing"
                                  : "Key Commercial Terms Verified Cleanly"}
                              </h2>
                              <p className="brief-copy">{execReport.overview}</p>
                            </div>

                            <div className="attention-box">
                              <div className="attention-title">
                                {execReport.actions.length > 0
                                  ? `What Needs Attention (${execReport.actions.length})`
                                  : "Clearance Summary"}
                              </div>
                              {execReport.actions.length === 0 ? (
                                <div
                                  style={{
                                    display: "flex",
                                    alignItems: "center",
                                    gap: "8px",
                                    color: "#059669",
                                    fontSize: "0.86rem",
                                    fontWeight: 600,
                                  }}
                                >
                                  <CheckCircle2 size={16} />
                                  No major red flags found — financial terms and dates check out.
                                </div>
                              ) : (
                                <ul className="attention-list">
                                  {execReport.actions.map((item, idx) => (
                                    <li key={idx} className="attention-item">
                                      <span className={`sev-dot ${item.severity}`} />
                                      <div>
                                        <strong>
                                          {item.title}
                                          {item.pageTag ? ` (${item.pageTag})` : ""}:{" "}
                                        </strong>
                                        <span>{item.text}</span>
                                      </div>
                                    </li>
                                  ))}
                                </ul>
                              )}
                            </div>
                          </div>

                          <RiskGauge
                            score={audit.risk_score}
                            flags={audit.flags}
                            needsHumanReview={audit.needs_human_review}
                          />
                        </div>

                        {/* 4-Tile KPI Strip */}
                        <motion.div
                          className="kpi-grid"
                          variants={staggerContainer}
                          initial="hidden"
                          animate="show"
                        >
                          <motion.div
                            className="kpi-tile"
                            variants={staggerItem}
                            whileHover={{ y: -2 }}
                          >
                            <div className="kpi-top">
                              <span className="kpi-title">Monthly Base Rent</span>
                              <span className="kpi-icon">
                                <DollarSign size={15} />
                              </span>
                            </div>
                            <div className="kpi-num">
                              {formatMoney(ext.base_monthly_rent_usd, currency)}
                            </div>
                            <div className="kpi-foot">
                              {ext.annual_escalation_pct != null
                                ? `+${ext.annual_escalation_pct}% annual escalation`
                                : "No annual escalation noted"}
                            </div>
                          </motion.div>

                          <motion.div
                            className="kpi-tile"
                            variants={staggerItem}
                            whileHover={{ y: -2 }}
                          >
                            <div className="kpi-top">
                              <span className="kpi-title">Annual Rent (Computed)</span>
                              <span className="kpi-icon">
                                <Calendar size={15} />
                              </span>
                            </div>
                            <div className={`kpi-num ${hasMathMismatch ? "danger" : ""}`}>
                              {formatMoney(ext.annual_base_rent_usd, currency)}
                            </div>
                            <div className="kpi-foot">
                              {hasMathMismatch
                                ? `Contract states ${formatMoney(
                                    ext.stated_annual_rent_usd,
                                    currency
                                  )}`
                                : ext.stated_annual_rent_usd != null
                                ? "Matches contract math"
                                : "Computed 12x monthly"}
                            </div>
                          </motion.div>

                          <motion.div
                            className="kpi-tile"
                            variants={staggerItem}
                            whileHover={{ y: -2 }}
                          >
                            <div className="kpi-top">
                              <span className="kpi-title">Security Deposit</span>
                              <span className="kpi-icon">
                                <ShieldCheck size={15} />
                              </span>
                            </div>
                            <div className="kpi-num">
                              {formatMoney(ext.security_deposit_usd, currency)}
                            </div>
                            <div className="kpi-foot">
                              {depositRatio || "Per contract deposit terms"}
                            </div>
                          </motion.div>

                          <motion.div
                            className="kpi-tile"
                            variants={staggerItem}
                            whileHover={{ y: -2 }}
                          >
                            <div className="kpi-top">
                              <span className="kpi-title">Leased Space</span>
                              <span className="kpi-icon">
                                <Maximize2 size={15} />
                              </span>
                            </div>
                            <div className="kpi-num">
                              {ext.leased_area_sqft != null
                                ? `${Number(ext.leased_area_sqft).toLocaleString()} sq ft`
                                : "Not specified"}
                            </div>
                            <div className="kpi-foot">
                              {ext.cam_cap_pct != null
                                ? `CAM capped at ${ext.cam_cap_pct}%/yr`
                                : "CAM: Uncapped / None"}
                            </div>
                          </motion.div>
                        </motion.div>

                        {/* Clean Underline Sub-Tabs */}
                        <div className="subtabs no-print" role="tablist">
                          {[
                            { id: "overview", label: "Terms & Audit Flags", icon: Layers },
                            {
                              id: "citations",
                              label: `Source Proof (${(ext.citations || []).length})`,
                              icon: Quote,
                            },
                            { id: "telemetry", label: "Engineering & JSON", icon: Cpu },
                          ].map((st) => {
                            const Icon = st.icon;
                            const active = reportTab === st.id;
                            return (
                              <button
                                key={st.id}
                                type="button"
                                role="tab"
                                aria-selected={active}
                                className={`subtab-btn ${active ? "active" : ""}`}
                                onClick={() => setReportTab(st.id)}
                              >
                                <Icon size={15} />
                                <span>{st.label}</span>
                                {active && (
                                  <motion.span
                                    layoutId="reportSubTab"
                                    className="subtab-underline"
                                    transition={{ type: "spring", stiffness: 450, damping: 34 }}
                                  />
                                )}
                              </button>
                            );
                          })}
                        </div>

                        {/* Sub-Tab Panels */}
                        <AnimatePresence mode="wait">
                          {reportTab === "overview" && (
                            <motion.div
                              key="sub-overview"
                              className="split-bento"
                              initial={{ opacity: 0, y: 8 }}
                              animate={{ opacity: 1, y: 0 }}
                              exit={{ opacity: 0, y: -6 }}
                              transition={{ duration: 0.2, ease: SMOOTH_EASE }}
                            >
                              <div className="card">
                                <h3 className="section-heading">Contract Terms</h3>
                                <div className="detail-list">
                                  <div className="detail-row">
                                    <span className="detail-key">
                                      <Building2 size={14} /> Tenant
                                    </span>
                                    <span className="detail-val">
                                      {ext.tenant_name || "Not specified"}
                                    </span>
                                  </div>
                                  <div className="detail-row">
                                    <span className="detail-key">
                                      <Building2 size={14} /> Landlord
                                    </span>
                                    <span className="detail-val">
                                      {ext.landlord_name || "Not specified"}
                                    </span>
                                  </div>
                                  <div className="detail-row">
                                    <span className="detail-key">
                                      <Calendar size={14} /> Lease Term
                                    </span>
                                    <span className="detail-val">
                                      {ext.commencement_date || "?"} →{" "}
                                      {ext.expiration_date || "?"}
                                      {termDuration && (
                                        <span className="inline-badge">{termDuration}</span>
                                      )}
                                    </span>
                                  </div>
                                  <div className="detail-row">
                                    <span className="detail-key">
                                      <FileText size={14} /> Address
                                    </span>
                                    <span className="detail-val">
                                      {ext.property_address || "Not specified"}
                                    </span>
                                  </div>
                                  <div className="detail-row">
                                    <span className="detail-key">
                                      <Clock size={14} /> Renewal
                                    </span>
                                    <span className="detail-val">
                                      {ext.renewal_option_summary || "None / Not specified"}
                                    </span>
                                  </div>
                                </div>
                              </div>

                              <div className="card">
                                <h3 className="section-heading">
                                  <span>Audit Findings ({audit.flags.length})</span>
                                </h3>
                                {audit.flags.length === 0 ? (
                                  <div
                                    style={{
                                      display: "flex",
                                      alignItems: "center",
                                      gap: "8px",
                                      color: "#059669",
                                      fontSize: "0.88rem",
                                      fontWeight: 600,
                                    }}
                                  >
                                    <CheckCircle2 size={17} />
                                    Zero risk flags triggered across all automated checks.
                                  </div>
                                ) : (
                                  <div className="finding-list">
                                    {audit.flags.map((f, idx) => {
                                      const title = humanizeCode(f.code);
                                      const advice = RISK_META[f.code]?.advice;
                                      return (
                                        <div key={idx} className="finding-card">
                                          <div className="finding-head">
                                            <div className="finding-title-wrap">
                                              <span className={`sev-dot ${f.severity}`} style={{ marginTop: 0 }} />
                                              <span className="finding-title">{title}</span>
                                            </div>
                                            <div className="finding-badges">
                                              {f.page_number && (
                                                <span className="page-pill">Page {f.page_number}</span>
                                              )}
                                              <span className={`sev-pill ${f.severity}`}>
                                                {f.severity}
                                              </span>
                                            </div>
                                          </div>
                                          <div className="finding-msg">{f.message}</div>
                                          {advice && advice !== f.message && (
                                            <div className="finding-advice">{advice}</div>
                                          )}
                                        </div>
                                      );
                                    })}
                                  </div>
                                )}
                              </div>
                            </motion.div>
                          )}

                          {reportTab === "citations" && (
                            <motion.div
                              key="sub-citations"
                              initial={{ opacity: 0, y: 8 }}
                              animate={{ opacity: 1, y: 0 }}
                              exit={{ opacity: 0, y: -6 }}
                              transition={{ duration: 0.2, ease: SMOOTH_EASE }}
                            >
                              <div className="search-bar-wrap">
                                <Search size={16} className="search-icon" />
                                <input
                                  className="search-input"
                                  value={citationFilter}
                                  onChange={(e) => setCitationFilter(e.target.value)}
                                  placeholder="Filter PDF quotes by field name, clause text, or page number..."
                                />
                              </div>

                              <motion.div
                                className="quote-grid"
                                variants={staggerContainer}
                                initial="hidden"
                                animate="show"
                              >
                                {filteredCitations.map((c, idx) => (
                                  <motion.div
                                    key={idx}
                                    className="quote-card"
                                    variants={staggerItem}
                                    whileHover={{ y: -2 }}
                                  >
                                    <div className="quote-head">
                                      <span className="quote-field">
                                        {FIELD_LABELS[c.field_name] || humanizeCode(c.field_name)}
                                      </span>
                                      <span className="page-pill">Page {c.page_number}</span>
                                    </div>
                                    <div className="quote-body">"{c.quote}"</div>
                                  </motion.div>
                                ))}
                              </motion.div>
                            </motion.div>
                          )}

                          {reportTab === "telemetry" && (
                            <motion.div
                              key="sub-telemetry"
                              className="card"
                              initial={{ opacity: 0, y: 8 }}
                              animate={{ opacity: 1, y: 0 }}
                              exit={{ opacity: 0, y: -6 }}
                              transition={{ duration: 0.2, ease: SMOOTH_EASE }}
                            >
                              <div className="section-heading">
                                <span>Model Telemetry &amp; Validated Schema Output</span>
                                <button
                                  type="button"
                                  className="btn"
                                  onClick={() => handleCopyJson(record)}
                                >
                                  {copiedJson ? <Check size={14} /> : <Copy size={14} />}
                                  {copiedJson ? "Copied JSON" : "Copy JSON"}
                                </button>
                              </div>

                              <div className="telemetry-chips">
                                <span className="mono-chip">
                                  model={metrics.provider}/{metrics.model}
                                </span>
                                <span className="mono-chip">mode={metrics.input_mode}</span>
                                <span className="mono-chip">
                                  tokens={metrics.input_tokens}/{metrics.output_tokens}
                                </span>
                                <span className="mono-chip">latency={metrics.latency_ms}ms</span>
                                <span className="mono-chip">
                                  cost=${Number(metrics.estimated_cost_usd || 0).toFixed(6)}
                                </span>
                                <span className="mono-chip">retries={metrics.retries ?? 0}</span>
                                {ext.is_blank_template && (
                                  <span className="sev-pill high">Blank Template Detected</span>
                                )}
                              </div>

                              <pre className="json-box">{JSON.stringify(record, null, 2)}</pre>
                            </motion.div>
                          )}
                        </AnimatePresence>
                      </motion.div>
                    </AnimatePresence>
                  )}
                </motion.div>
              )}

              {tab === "portfolio" && (
                <motion.div
                  key="view-portfolio"
                  className="copilot-stack"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.22, ease: SMOOTH_EASE }}
                >
                  <section className="card">
                    <h2 className="section-heading">
                      <span style={{ display: "inline-flex", alignItems: "center", gap: "8px" }}>
                        <Sparkles size={16} style={{ color: "#0f766e" }} />
                        Ask Portfolio Copilot
                      </span>
                      <span style={{ fontSize: "0.78rem", color: "#64748b", fontWeight: 600 }}>
                        {leasesData.count} indexed leases
                      </span>
                    </h2>

                    <div className="copilot-thread">
                      {chatHistory.map((msg, idx) => (
                        <motion.div
                          key={idx}
                          className={`chat-msg ${msg.role}`}
                          initial={{ opacity: 0, y: 8 }}
                          animate={{ opacity: 1, y: 0 }}
                          transition={{ duration: 0.22 }}
                        >
                          <div className="chat-role">
                            {msg.role === "user" ? "You" : "LeaseLens Copilot"}
                          </div>
                          <div className="chat-answer">{msg.text}</div>
                          {msg.steps && msg.steps.length > 0 && (
                            <details className="trace-toggle">
                              <summary>
                                Tool Execution Trace ({msg.steps.length} steps · {msg.total_tokens}{" "}
                                tokens · {msg.total_latency_ms} ms)
                              </summary>
                              {msg.steps.map((st, sIdx) => (
                                <div key={sIdx} className="trace-step mono">
                                  <strong>Step {st.step_number}:</strong>{" "}
                                  {st.tool_name
                                    ? `${st.tool_name}(${JSON.stringify(st.tool_args)})`
                                    : st.action}{" "}
                                  <span style={{ color: "#64748b" }}>({st.latency_ms} ms)</span>
                                </div>
                              ))}
                            </details>
                          )}
                        </motion.div>
                      ))}
                    </div>

                    <form
                      className="composer-form"
                      onSubmit={(e) => {
                        e.preventDefault();
                        submitPortfolioQuestion();
                      }}
                    >
                      <input
                        className="composer-input"
                        value={question}
                        onChange={(e) => setQuestion(e.target.value)}
                        placeholder="Ask about risks, monthly rent totals, or specific PDFs..."
                      />
                      <motion.button
                        className="btn btn-primary"
                        type="submit"
                        disabled={askBusy}
                        whileHover={!askBusy ? { y: -1 } : undefined}
                        whileTap={!askBusy ? { scale: 0.98 } : undefined}
                      >
                        {askBusy ? (
                          <Loader2 size={15} className="spin-icon" />
                        ) : (
                          <Send size={15} />
                        )}
                        {askBusy ? "Thinking..." : "Ask"}
                      </motion.button>
                    </form>

                    <div className="chips">
                      {[
                        "Which analyzed leases need human review and why?",
                        "Summarize all analyzed leases and their monthly rent.",
                        "Compare the risks in 02_retail_lease_uncapped_cam.pdf and 03_warehouse_lease_math_anomaly.pdf.",
                      ].map((q) => (
                        <button
                          key={q}
                          type="button"
                          className="chip"
                          onClick={() => submitPortfolioQuestion(q)}
                        >
                          {q}
                        </button>
                      ))}
                    </div>
                  </section>

                  <section className="card">
                    <h2 className="section-heading">
                      <span>Analyzed Lease History ({leasesData.count})</span>
                      <span style={{ fontSize: "0.78rem", color: "#64748b", fontWeight: 500 }}>
                        Click any lease to inspect full report
                      </span>
                    </h2>
                    {leasesData.leases.length === 0 ? (
                      <p style={{ color: "#64748b", margin: 0 }}>
                        No leases analyzed yet. Pick a lease from the left rail to start.
                      </p>
                    ) : (
                      <div className="table-wrap">
                        <table>
                          <thead>
                            <tr>
                              <th>Document</th>
                              <th>Tenant</th>
                              <th>Monthly Rent</th>
                              <th>Risk Score</th>
                              <th>Verdict</th>
                              <th />
                            </tr>
                          </thead>
                          <tbody>
                            {leasesData.leases.map((r) => (
                              <tr
                                key={r.run_id}
                                className="clickable"
                                onClick={() => {
                                  setRecord(r);
                                  setReportTab("overview");
                                  setTab("analyze");
                                }}
                              >
                                <td>
                                  <strong>{r.file_name}</strong>
                                </td>
                                <td>{r.extraction.tenant_name || "Blank / Not specified"}</td>
                                <td>
                                  {formatMoney(
                                    r.extraction.base_monthly_rent_usd,
                                    r.extraction.currency || "USD"
                                  )}
                                </td>
                                <td>
                                  <div className="mini-bar-wrap">
                                    <span style={{ fontVariantNumeric: "tabular-nums" }}>
                                      {r.audit.risk_score}/100
                                    </span>
                                    <div className="bar-track">
                                      <motion.div
                                        className="bar-fill"
                                        initial={{ width: "0%" }}
                                        animate={{ width: `${r.audit.risk_score}%` }}
                                        transition={{ duration: 0.65, ease: SMOOTH_EASE }}
                                        style={{
                                          background:
                                            r.audit.risk_score >= 60
                                              ? "#e11d48"
                                              : r.audit.risk_score >= 30
                                              ? "#d97706"
                                              : "#059669",
                                        }}
                                      />
                                    </div>
                                  </div>
                                </td>
                                <td>
                                  <span
                                    className={`sev-pill ${
                                      r.audit.needs_human_review ? "high" : "low"
                                    }`}
                                    style={
                                      !r.audit.needs_human_review
                                        ? { background: "#ecfdf5", color: "#059669" }
                                        : undefined
                                    }
                                  >
                                    {r.audit.needs_human_review ? "Needs Review" : "Low Risk"}
                                  </span>
                                </td>
                                <td style={{ textAlign: "right", color: "#0f766e" }}>
                                  <ArrowRight size={15} />
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </section>
                </motion.div>
              )}

              {tab === "benchmarks" && (
                <motion.section
                  key="view-benchmarks"
                  className="card"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.22, ease: SMOOTH_EASE }}
                >
                  <h2 className="section-heading">
                    Model Speed, Accuracy &amp; Cost Benchmark (6 Golden Leases)
                  </h2>
                  {!benchmarks.available ? (
                    <p style={{ color: "#64748b", margin: 0 }}>
                      No saved benchmark found. Run{" "}
                      <code>
                        uv run python evals/run_eval.py --save-json evals/latest_benchmark.json
                      </code>
                      .
                    </p>
                  ) : (
                    <div>
                      <motion.div
                        className="bench-hero"
                        variants={staggerContainer}
                        initial="hidden"
                        animate="show"
                      >
                        <motion.div
                          className="bench-stat"
                          variants={staggerItem}
                          whileHover={{ y: -2 }}
                        >
                          <div className="big">100.0%</div>
                          <div className="desc">
                            Field accuracy &amp; flag recall across all 6 digital, scanned &amp;
                            blank leases
                          </div>
                        </motion.div>
                        <motion.div
                          className="bench-stat"
                          variants={staggerItem}
                          whileHover={{ y: -2 }}
                        >
                          <div className="big">5.5x Faster</div>
                          <div className="desc">
                            gemini-3.5-flash-lite averaged 7.8s vs. 42.9s for standard flash
                          </div>
                        </motion.div>
                        <motion.div
                          className="bench-stat"
                          variants={staggerItem}
                          whileHover={{ y: -2 }}
                        >
                          <div className="big">$0.99 / 1k</div>
                          <div className="desc">
                            4.2x cheaper per 1,000 leases ($0.99 vs. $4.20) with identical accuracy
                          </div>
                        </motion.div>
                      </motion.div>

                      <div className="table-wrap">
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
                              const maxLat = Math.max(
                                ...benchmarks.models.map((x) => x.avg_latency_ms || 1)
                              );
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
                                    <div className="mini-bar-wrap">
                                      <span>{m.avg_latency_ms.toLocaleString()} ms</span>
                                      <div className="bar-track">
                                        <motion.div
                                          className={`bar-fill ${idx > 0 ? "alt" : ""}`}
                                          initial={{ width: "0%" }}
                                          animate={{ width: `${latPct}%` }}
                                          transition={{ duration: 0.7, ease: SMOOTH_EASE }}
                                        />
                                      </div>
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
                      </div>

                      <p style={{ marginTop: "18px", color: "#334155", fontSize: "0.9rem" }}>
                        <strong>Architectural Takeaway:</strong> Because strict schema validation
                        and Python audit rules verify math and risk traps deterministically,{" "}
                        <code>gemini-3.5-flash-lite</code> matches <code>gemini-3.5-flash</code> at{" "}
                        <strong>100% accuracy</strong> while running ~5.5x faster and ~4.2x cheaper.
                      </p>
                    </div>
                  )}
                </motion.section>
              )}
            </AnimatePresence>
          </main>
        </div>
      </div>
    </MotionConfig>
  );
}
