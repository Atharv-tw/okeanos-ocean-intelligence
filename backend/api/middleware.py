import time
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from utils.logger import setup_logger

logger = setup_logger(__name__)

class LoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start_time = time.time()
        
        # Extract basic request info
        method = request.method
        url = request.url.path
        client_ip = request.client.host if request.client else "unknown"
        
        try:
            response = await call_next(request)
            process_time = time.time() - start_time
            status_code = response.status_code
            
            logger.info(
                f"{method} {url} - Status: {status_code} - "
                f"Time: {process_time:.4f}s - IP: {client_ip}"
            )
            return response
            
        except Exception as e:
            process_time = time.time() - start_time
            logger.error(
                f"{method} {url} - Status: 500 - "
                f"Time: {process_time:.4f}s - IP: {client_ip} - "
                f"Exception: {str(e)}"
            )
            raise e
