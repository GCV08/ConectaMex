from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from app.database import get_supabase_client
from app.auth import router as auth_router
from app.routers import perfiles_router, solicitudes_router, ine_router, expedientes_nacimiento_router, chatbot_router

app = FastAPI(
    title="ConectaMEX API",
    description="Backend de simulación académica de trámites en México",
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(perfiles_router.router)
app.include_router(solicitudes_router.router)
app.include_router(ine_router.router)
app.include_router(expedientes_nacimiento_router.router)
app.include_router(chatbot_router.router)

@app.get("/")
def root():
    return {
        "status": "ok",
        "project": "ConectaMEX",
        "simulada": True,
    }