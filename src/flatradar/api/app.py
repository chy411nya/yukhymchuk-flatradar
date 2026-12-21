import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from flatradar.api.routes import router
from flatradar.errors import StorageError

logger = logging.getLogger(__name__)

DESCRIPTION = "Оголошення про оренду й продаж нерухомості: перелік із фільтрами, створення, статистика за містами та районами."


def create_app() -> FastAPI:
    """Фабрика застосунку: зручно для тестів і для різних конфігурацій."""
    app = FastAPI(title="FlatRadar API", version="0.1.0", description=DESCRIPTION)
    app.include_router(router)

    @app.exception_handler(StorageError)
    def storage_is_unavailable(request: Request, exc: StorageError) -> JSONResponse:
        """Збій сховища — це 503, а не 500: клієнту варто спробувати пізніше."""
        logger.error("storage unavailable: %s", exc)
        return JSONResponse(status_code=503, content={"detail": "сховище тимчасово недоступне"})

    return app


app = create_app()
