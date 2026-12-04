import React, { useEffect, useMemo, useState } from "react";
import { Activity, AlertCircle, ArrowUpRight, CheckCircle2, ChevronRight, CloudUpload, Download, Filter, LoaderCircle, MessageSquareText, RefreshCw, Search, Sparkles, Utensils, X } from "lucide-react";

const api = async (url, options = {}) => {
  const response = await fetch(url, options);
  const contentType = response.headers.get("content-type") || "";
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    if (contentType.includes("application/json")) {
      const data = await response.json();
      message = data.error || data.detail || message;
    } else {
      message = await response.text();
    }
    throw new Error(message);
  }
  return contentType.includes("application/json") ? response.json() : response;
};

function App() {
  const [dashboard, setDashboard] = useState(null);
  const [status, setStatus] = useState(null);
  const [error, setError] = useState("");
  const [uploading, setUploading] = useState(false);
  const [file, setFile] = useState(null);
  const [selectedTheme, setSelectedTheme] = useState("");
  const [reviews, setReviews] = useState([]);
  const [city, setCity] = useState("");
  const [platform, setPlatform] = useState("");
  const [sentiment, setSentiment] = useState("");
  const [search, setSearch] = useState("");
  const [trends, setTrends] = useState([]);

  const refresh = async () => {
    try {
      const [d, s] = await Promise.all([api("/api/dashboard"), api("/api/status")]);
      setDashboard(d); setStatus(s); setError("");
      if (d.status === "completed") {
        const t = await api("/api/trends");
        setTrends(t.trends || []);
      }
    } catch (e) { setError(e.message); }
  };

  useEffect(() => { refresh(); }, []);
  useEffect(() => {
    if (!status || status.status !== "processing") return;
    const timer = setInterval(refresh, 1800);
    return () => clearInterval(timer);
  }, [status?.status]);

  useEffect(() => {
    if (!selectedTheme) { setReviews([]); return; }
    const params = new URLSearchParams();
    if (city) params.set("city", city);
    if (platform) params.set("platform", platform);
    if (sentiment) params.set("sentiment", sentiment);
    api(`/api/themes/${encodeURIComponent(selectedTheme)}/reviews?${params}`)
      .then(data => setReviews(data.reviews || []))
      .catch(e => setError(e.message));
  }, [selectedTheme, city, platform, sentiment, dashboard?.status]);

  const upload = async (event) => {
    event.preventDefault();
    if (!file) return;
    setUploading(true); setError("");
    const body = new FormData(); body.append("file", file);
    try {
      await api("/api/import", { method: "POST", body });
      setSelectedTheme(""); setCity(""); setPlatform(""); setSentiment("");
      setStatus({ status: "processing" }); setFile(null);
      document.getElementById("csv-file").value = "";
      await refresh();
    } catch (e) { setError(e.message); }
    finally { setUploading(false); }
  };

  const download = async () => {
    try {
      const response = await api("/api/export/labels.csv");
      const blob = await response.blob();
      const href = URL.createObjectURL(blob);
      const a = document.createElement("a"); a.href = href; a.download = "labels.csv"; a.click();
      URL.revokeObjectURL(href);
    } catch (e) { setError(e.message); }
  };

  const filteredReviews = useMemo(() => reviews.filter(r =>
    `${r.review_id} ${r.review_text} ${r.city} ${r.platform}`.toLowerCase().includes(search.toLowerCase())
  ), [reviews, search]);

  const themes = dashboard?.themes || [];
  const total = dashboard?.total_reviews || 0;
  const labels = dashboard?.total_labels || 0;
  const positive = themes.reduce((n, t) => n + t.positive, 0);
  const negative = themes.reduce((n, t) => n + t.negative, 0);
  const positivePct = labels ? Math.round(positive / labels * 100) : 0;

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><Utensils size={19}/></div><div><strong>zesto</strong><span>REVIEW INTELLIGENCE</span></div></div>
      <div className="side-label">WORKSPACE</div>
      <div className="nav-item active"><Activity size={17}/> Overview</div>
      <div className="side-note"><Sparkles size={15}/> <span>Customer voice, made clear.</span></div>
      <div className="sidebar-bottom"><div className="status-dot"/> API connection <span className="connected">Live</span></div>
    </aside>

    <main className="main">
      <header className="topbar">
        <div><div className="eyebrow">CUSTOMER EXPERIENCE / ANALYTICS</div><h1>Review intelligence</h1><p>Understand what customers are saying, and why.</p></div>
        <button className="icon-button" onClick={refresh} title="Refresh"><RefreshCw size={17}/></button>
      </header>

      {error && <div className="alert"><AlertCircle size={18}/><span>{error}</span><button onClick={() => setError("")}><X size={16}/></button></div>}

      <section className="upload-strip">
        <div className="upload-icon"><CloudUpload size={21}/></div>
        <div className="upload-copy"><strong>Import customer reviews</strong><span>Upload a CSV file · Up to 1,000 rows · UTF-8 format</span></div>
        <form onSubmit={upload} className="upload-form">
          <label className="file-picker" htmlFor="csv-file">{file ? file.name : "Choose CSV"}</label>
          <input id="csv-file" type="file" accept=".csv,text/csv" onChange={e => setFile(e.target.files?.[0] || null)} />
          <button className="primary-button" disabled={!file || uploading || status?.status === "processing"}>{uploading ? <LoaderCircle className="spin" size={16}/> : "Import data"} <ArrowUpRight size={15}/></button>
        </form>
      </section>

      {status?.status === "processing" && <div className="processing"><LoaderCircle className="spin" size={18}/><div><strong>Analyzing your reviews</strong><span>{status.processed_reviews || 0} of {status.total_reviews || 0} reviews processed. The dashboard will update automatically.</span></div></div>}
      {status?.status === "failed" && <div className="alert"><AlertCircle size={18}/> Processing failed: {status.error || "Please try importing again."}</div>}

      {!total && status?.status !== "processing" ? <div className="empty-state"><div className="empty-illustration"><MessageSquareText size={34}/></div><h2>Your insights start here</h2><p>Upload your reviews CSV to discover customer themes, sentiment and trends.</p><div className="required-fields">Required columns: review_id, date, city, platform, rating, review_text</div></div> :
      <React.Fragment>
        <section className="metric-grid">
          <Metric label="Reviews analyzed" value={total.toLocaleString()} detail="Customer feedback records" icon={<MessageSquareText size={18}/>} />
          <Metric label="Theme mentions" value={labels.toLocaleString()} detail="Review and theme pairs" icon={<Sparkles size={18}/>} />
          <Metric label="Positive sentiment" value={`${positivePct}%`} detail={`${positive.toLocaleString()} positive mentions`} icon={<CheckCircle2 size={18}/>} />
          <Metric label="Negative mentions" value={negative.toLocaleString()} detail="Areas needing attention" icon={<Activity size={18}/>} />
        </section>

        <section className="content-grid">
          <div className="panel theme-panel">
            <div className="panel-heading"><div><div className="eyebrow">WHAT CUSTOMERS TALK ABOUT</div><h2>Discovered themes</h2></div><span className="count-pill">{themes.length} themes</span></div>
            <div className="theme-list">
              {themes.map((t, i) => <button key={t.theme} className={`theme-row ${selectedTheme === t.theme ? "selected" : ""}`} onClick={() => setSelectedTheme(t.theme)}>
                <div className="theme-rank">{String(i + 1).padStart(2, "0")}</div>
                <div className="theme-info"><strong>{t.theme}</strong><span>{Object.entries(t.sub_themes || {}).sort((a,b)=>b[1]-a[1]).slice(0,3).map(x=>x[0]).join(" · ")}</span></div>
                <div className="theme-volume"><strong>{t.count}</strong><span>mentions</span></div>
                <ChevronRight size={17} className="chevron"/>
              </button>)}
              {!themes.length && <div className="muted-empty">No theme labels are available yet.</div>}
            </div>
          </div>

          <div className="right-column">
            <div className="panel sentiment-panel">
              <div className="panel-heading"><div><div className="eyebrow">OVERALL CUSTOMER MOOD</div><h2>Sentiment split</h2></div></div>
              <div className="sentiment-bar"><span className="positive" style={{width: `${labels ? positive/labels*100 : 0}%`}}/><span className="neutral" style={{width: `${labels ? themes.reduce((n,t)=>n+t.neutral,0)/labels*100 : 0}%`}}/><span className="negative" style={{width: `${labels ? negative/labels*100 : 0}%`}}/></div>
              <div className="sentiment-legend">
                <Legend color="green" label="Positive" value={positive}/>
                <Legend color="gray" label="Neutral" value={themes.reduce((n,t)=>n+t.neutral,0)}/>
                <Legend color="red" label="Negative" value={negative}/>
              </div>
            </div>
            <div className="panel trends-panel">
              <div className="panel-heading"><div><div className="eyebrow">TRACK EXPERIENCE OVER TIME</div><h2>Sentiment trends</h2></div><span className="trend-icon"><Activity size={17}/></span></div>
              {trends.length ? <div className="trend-chart">
                {trends.map(row => {
                  const sum = row.positive + row.negative + row.neutral || 1;
                  return <div className="trend-column" key={row.month}><div className="stack" title={`${row.positive} positive / ${row.negative} negative`}><i className="positive" style={{height:`${row.positive/sum*100}%`}}/><i className="neutral" style={{height:`${row.neutral/sum*100}%`}}/><i className="negative" style={{height:`${row.negative/sum*100}%`}}/></div><span>{row.month.slice(5)}</span></div>
                })}
              </div> : <div className="chart-empty">Date-based sentiment will appear here after analysis.</div>}
              <div className="chart-foot"><span>Monthly theme mentions</span><span>{trends.length} months</span></div>
            </div>
          </div>
        </section>

        <section className="panel reviews-panel">
          <div className="panel-heading review-heading"><div><div className="eyebrow">VOICE OF THE CUSTOMER</div><h2>{selectedTheme ? `Reviews: ${selectedTheme}` : "Explore reviews"}</h2></div><button className="export-button" onClick={download}><Download size={16}/> Export labels</button></div>
          <div className="filter-row">
            <div className="search-box"><Search size={16}/><input placeholder="Search review text or ID..." value={search} onChange={e=>setSearch(e.target.value)}/></div>
            <select value={city} onChange={e=>setCity(e.target.value)}><option value="">All cities</option>{(dashboard?.cities||[]).map(x=><option key={x}>{x}</option>)}</select>
            <select value={platform} onChange={e=>setPlatform(e.target.value)}><option value="">All platforms</option>{(dashboard?.platforms||[]).map(x=><option key={x}>{x}</option>)}</select>
            <select value={sentiment} onChange={e=>setSentiment(e.target.value)}><option value="">All sentiment</option><option value="positive">Positive</option><option value="negative">Negative</option><option value="neutral">Neutral</option></select>
            <span className="filter-count"><Filter size={14}/> {selectedTheme ? filteredReviews.length : "Select a theme"}</span>
          </div>
          {!selectedTheme ? <div className="muted-empty">Choose a theme above to inspect the reviews assigned to it.</div> :
            <div className="review-list">{filteredReviews.map(r=><article className="review-card" key={r.review_id}>
              <div className="review-meta"><strong>{r.review_id}</strong><span>{r.date || "No date"}</span><span>{r.city}</span><span>{r.platform}</span>{r.rating != null && <span className="rating">★ {r.rating}</span>}</div>
              <p>{r.review_text}</p>
              <div className="review-tags">{r.labels.map((l,i)=><span key={i} className={`tag ${l.sentiment}`}>{l.sub_theme || selectedTheme} · {l.sentiment}</span>)}</div>
            </article>)}{!filteredReviews.length && <div className="muted-empty">No reviews match these filters.</div>}</div>
          }
        </section>
      </React.Fragment>}
      <footer> ZESTO CUSTOMER REVIEW INTELLIGENCE <span>·</span> Built for clearer customer understanding</footer>
    </main>
  </div>;
}

function Metric({label,value,detail,icon}) {
  return <div className="metric-card"><div className="metric-top"><span>{label}</span><div className="metric-icon">{icon}</div></div><strong>{value}</strong><small>{detail}</small></div>;
}
function Legend({color,label,value}) { return <div className="legend-item"><i className={color}/><span>{label}</span><strong>{value.toLocaleString()}</strong></div>; }

export default App;
