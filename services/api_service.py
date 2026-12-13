import requests
from const.config import API_URL, API_KEY
from utils.logger import logger
import time

class ServerService:
    def __init__(self):
        self.base_url = API_URL
        self.headers = {
            "x-api-key": API_KEY,
            "Content-Type": "application/json"
        }

    def fetch_servers(self):
        try:
            response = requests.get(
                f"{API_URL}/api/v2/launcher/servers",
                headers=self.headers,
                timeout=10
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error(f"Error al obtener servidores: {e}", exc_info=True)
            return []
    
    def fetch_news(self):
        """
        Últimas noticias resumidas: {"newsUrl": str|None, "items": [{id, title,
        category, pinned, publishedAt, url}]}. Devuelve None si la API no respondió.
        """
        try:
            response = requests.get(
                f"{API_URL}/api/v2/launcher/news",
                headers=self.headers,
                timeout=8
            )
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict) or not isinstance(data.get("items"), list):
                raise ValueError("Respuesta de noticias inválida")
            return data
        except Exception as e:
            logger.error(f"Error al obtener noticias: {e}")
            return None

    def fetch_status(self):
        """
        Estado del servidor y próximos eventos: {"online", "players", "serverTime",
        "events"}. Devuelve None si la API no respondió.
        """
        try:
            response = requests.get(
                f"{API_URL}/api/v2/launcher/status",
                headers=self.headers,
                timeout=8
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.warning(f"Error al obtener el estado del servidor: {e}")
            return None

    def download_and_replace_config(self, base_url, file_path_api, local_filename="ServerInfo.sse"):
        """
        Descarga el archivo desde la API y pisa el archivo local.
        base_url: ej. "http://localhost:3000"
        file_path_api: ej. "/downloads/Mu99bClassic/ServerInfo.sse"
        """
        logger.info(f"Descargando configuración desde {base_url}{file_path_api}...")
        url = f"{base_url}{file_path_api}"
        
        try:
            response = requests.get(
                url,
                headers=self.headers,
                timeout=15
            )
            response.raise_for_status() # Lanza error si hay 404 o 500
            
            # Escribir el archivo (esto pisa el anterior automáticamente)
            with open(local_filename, "wb") as f:
                f.write(response.content)
            
            logger.info(f"Archivo {local_filename} actualizado con éxito.")
            return True
        except Exception as e:
            logger.error(f"Error al descargar configuración ({url}): {e}", exc_info=True)
            raise e # Re-lanzamos para que la UI sepa que falló
