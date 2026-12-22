from fastapi import APIRouter

from app.api import audit, auth, correlations, dashboard, graph, images, inputs, investigations, osint, processing, reports, similarity, sources, universal_search

# Every versioned router is registered here, and only here.
api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(dashboard.router)
api_router.include_router(investigations.router)
api_router.include_router(inputs.router)
api_router.include_router(processing.router)
api_router.include_router(osint.router)
api_router.include_router(universal_search.router)
api_router.include_router(images.router)
api_router.include_router(similarity.router)
api_router.include_router(correlations.router)
api_router.include_router(graph.router)
api_router.include_router(reports.router)
api_router.include_router(audit.router)
api_router.include_router(sources.router)
