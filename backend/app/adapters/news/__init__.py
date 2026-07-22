from app.adapters.news.gnews_adapter import GNewsAdapter
from app.adapters.news.guardian_adapter import GuardianAdapter
from app.adapters.news.mediastack_adapter import MediastackAdapter
from app.adapters.news.newsapi_adapter import NewsAPIAdapter
from app.adapters.news.nytimes_adapter import NYTimesAdapter

__all__ = [
    "NewsAPIAdapter",
    "GuardianAdapter",
    "NYTimesAdapter",
    "GNewsAdapter",
    "MediastackAdapter",
]
