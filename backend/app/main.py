import logging
import os

from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.agent.router import router as agent_router
from app.auth.dependencies import get_current_user
from app.auth.router import router as auth_router
from app.chat.router import router as chat_router
from app.config import get_settings
from app.db.init_db import check_tables
from app.papers.router import router as papers_router
from app.projects.router import router as projects_router
from app.research_network.router import router as research_network_router
from app.threads.router import router as threads_router
from app.users.router import router as users_router

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # one line per database call
logger = logging.getLogger(__name__)
settings = get_settings()

app = FastAPI(
    title="CiteKit API",
    description="Modular FastAPI backend with Supabase integration",
    version="1.0.0"
)


# Registered before CORS so that error responses still get CORS headers
@app.middleware("http")
async def hide_unexpected_errors(request: Request, call_next):
    """Log unexpected errors and keep their details out of the response."""
    try:
        return await call_next(request)
    except Exception:
        logger.exception("Unhandled error: %s %s", request.method, request.url.path)
        return JSONResponse({"detail": "Internal server error"}, status_code=500)


app.add_middleware(
    CORSMiddleware,
    # Browsers send only scheme and host, also when the site is in a subfolder
    allow_origins=["{0.scheme}://{0.netloc}".format(urlsplit(settings.frontend_url))],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(projects_router)
app.include_router(chat_router)
app.include_router(threads_router)
app.include_router(papers_router)
# These spend shared third-party quota, so they need a signed-in user
app.include_router(agent_router, dependencies=[Depends(get_current_user)])
app.include_router(research_network_router, dependencies=[Depends(get_current_user)])


@app.on_event("startup")
def startup():
    print("Checking database tables...")
    check_tables()


@app.get("/")
def root():
    return {
        "message": "CiteKit API",
        "docs": "/docs",
        "version": "1.0.0"
    }


@app.get("/health")
def health_check():
    # Render sets the variable, which shows whether a deploy has gone live
    return {"status": "healthy", "version": os.environ.get("RENDER_GIT_COMMIT", "")[:7]}
