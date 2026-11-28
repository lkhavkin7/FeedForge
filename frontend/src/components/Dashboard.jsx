import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { SECTORS } from "../sectors.js";
import AIPanel from "./AIPanel.jsx";

// Satisfies FR-05, FR-06, FR-07, FR-08, UC-3, UC-5.
export default function Dashboard({ onLoggedOut }) {
  const [sector, setSector] = useState("");
  const [query, setQuery] = useState("");
  const [articles, setArticles] = useState([]);
  const [cacheDate, setCacheDate] = useState(null);
  const [lastRefreshed, setLastRefreshed] = useState(null);
  const [loading, setLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState(null);
  const [expandedArticleId, setExpandedArticleId] = useState(null);

  const loadArticles = useCallback(
    async (currentSector, currentQuery) => {
      setLoading(true);
      setError(null);
      try {
        const result = await api.getArticles(currentSector || undefined, currentQuery || undefined);
        setArticles(result.articles);
        setCacheDate(result.cache_date);
        setLastRefreshed(result.last_refreshed);
      } catch (err) {
        if (err.status === 401) {
          onLoggedOut();
          return;
        }
        setError(err.message || "Failed to load articles.");
      } finally {
        setLoading(false);
      }
    },
    [onLoggedOut],
  );

  useEffect(() => {
    loadArticles(sector, query);
    // Re-fetch whenever the sector filter changes; keyword search is
    // applied on submit (see handleSearchSubmit), not on every keystroke.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sector]);

  function handleSearchSubmit(e) {
    e.preventDefault();
    loadArticles(sector, query);
  }

  async function handleRefresh() {
    setRefreshing(true);
    setError(null);
    try {
      await api.refresh();
      await loadArticles(sector, query);
    } catch (err) {
      if (err.status === 401) {
        onLoggedOut();
        return;
      }
      setError(err.message || "Refresh failed.");
    } finally {
      setRefreshing(false);
    }
  }

  async function handleLogout() {
    try {
      await api.logout();
    } finally {
      onLoggedOut();
    }
  }

  return (
    <div>
      <div className="dash-head">
        <h1 className="dash-title">Dashboard</h1>
        <button type="button" className="btn" onClick={handleLogout}>
          Log out
        </button>
      </div>

      <p className="meta-strip">
        {cacheDate ? `Cache date: ${cacheDate}` : "No articles cached yet today."}
        {lastRefreshed && ` · last refreshed ${new Date(lastRefreshed).toLocaleTimeString()}`}
      </p>

      <div className="toolbar">
        <select value={sector} onChange={(e) => setSector(e.target.value)}>
          <option value="">All sectors</option>
          {SECTORS.map((s) => (
            <option key={s} value={s}>
              {s.replace("_", " ")}
            </option>
          ))}
        </select>

        <form onSubmit={handleSearchSubmit} className="search-form">
          <input
            type="text"
            placeholder="Search keyword..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button type="submit" className="btn">
            Search
          </button>
        </form>

        <button type="button" className="btn" onClick={handleRefresh} disabled={refreshing}>
          {refreshing ? "Refreshing..." : "Refresh now"}
        </button>
      </div>

      {error && <p className="form-error">{error}</p>}
      {loading && <p className="loading-text">Loading articles...</p>}

      {!loading && articles.length === 0 && <p className="empty-state">No articles match your current filters.</p>}

      <div className="article-list">
        {articles.map((article) => (
          <article key={article.article_id} className="article-card">
            <h3 className="article-title">{article.title}</h3>
            <p className="article-body">{article.body}</p>
            <div className="article-meta">
              <span className={`tag tag-${article.sector.toLowerCase()}`}>{article.sector.replace("_", " ")}</span>
              <span className="article-meta-text">
                {article.source_api} · {new Date(article.published_at).toLocaleString()}
              </span>
            </div>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() =>
                setExpandedArticleId(expandedArticleId === article.article_id ? null : article.article_id)
              }
            >
              {expandedArticleId === article.article_id ? "Close AI Assistant" : "AI Assistant"}
            </button>
            {expandedArticleId === article.article_id && <AIPanel articleId={article.article_id} />}
          </article>
        ))}
      </div>
    </div>
  );
}