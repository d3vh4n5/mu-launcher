"""
Compara los archivos del cliente con el manifest publicado y los baja.
Sin interfaz: la UI pasa callbacks para mostrar el progreso.
Las rutas del manifest son relativas a la carpeta del cliente.
"""
import hashlib
import json
import os
import threading


class ManifestItemError(Exception):
    """El archivo descargado no es el que dice el manifest."""


class UnsafePathError(ValueError):
    """Una ruta del manifest apunta fuera de la carpeta del cliente."""


# Nunca se borran aunque el manifest los liste en "deleted": el launcher se
# actualiza por su propio flujo y sin main.exe no hay juego.
PROTECTED_FILES = {"launcher.exe", "main.exe"}

CHUNK_SIZE = 256 * 1024


def resolve_inside(base_dir, rel_path):
    """Ruta absoluta de rel_path dentro de base_dir. Rechaza "..", rutas absolutas
    y unidades: un manifest roto o manipulado no puede tocar nada fuera del cliente."""
    base = os.path.abspath(base_dir)
    rel = os.path.normpath(str(rel_path).replace("/", os.sep))
    if os.path.isabs(rel) or os.path.splitdrive(rel)[0] or rel == os.curdir:
        raise UnsafePathError(rel_path)
    full = os.path.abspath(os.path.join(base, rel))
    if os.path.commonpath([os.path.normcase(base), os.path.normcase(full)]) != os.path.normcase(base) \
            or os.path.normcase(full) == os.path.normcase(base):
        raise UnsafePathError(rel_path)
    return full


def _local_path(item, base_dir):
    return resolve_inside(base_dir, item["path"])


def sha256_file(path):
    sha = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


class HashCache:
    """
    sha256 de los archivos del cliente ya calculados, por ruta, con su tamaño y
    fecha de modificación. Si el archivo no cambió desde entonces no se vuelve a
    leer entero: verificar el cliente pasa de leer varios GB a mirar fechas.

    Si el archivo no se puede leer o está roto se empieza vacío: en el peor caso
    se recalculan los hashes, como antes de existir la caché.
    """

    def __init__(self, path=None):
        self.path = path
        self._entries = {}
        self._dirty = False
        self._lock = threading.Lock()
        if path:
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    self._entries = data
            except (OSError, ValueError):
                pass

    @staticmethod
    def _key(full_path):
        return os.path.normcase(os.path.abspath(full_path))

    def sha256(self, full_path, force=False):
        """sha256 del archivo; usa el guardado si tamaño y fecha no cambiaron.
        force: leer el archivo igual (reparar: detecta archivos rotos que
        conservaron tamaño y fecha) y corregir lo guardado."""
        st = os.stat(full_path)
        key = self._key(full_path)
        with self._lock:
            entry = self._entries.get(key)
        if not force and entry and entry[0] == st.st_size and entry[1] == st.st_mtime_ns:
            return entry[2]
        sha = sha256_file(full_path)
        self.remember(full_path, sha, st)
        return sha

    def remember(self, full_path, sha, st=None):
        st = st or os.stat(full_path)
        with self._lock:
            self._entries[self._key(full_path)] = [st.st_size, st.st_mtime_ns, sha.lower()]
            self._dirty = True

    def forget(self, full_path):
        with self._lock:
            if self._entries.pop(self._key(full_path), None) is not None:
                self._dirty = True

    def save(self):
        if not self.path or not self._dirty:
            return
        with self._lock:
            data = dict(self._entries)
            self._dirty = False
        tmp = f"{self.path}.tmp"
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, self.path)
        except OSError:
            pass  # sin caché solo se pierde velocidad


def needs_download(item, base_dir=".", cache=None, force=False):
    """True si el archivo falta o es distinto del publicado.
    force: calcular el sha256 sin confiar en la caché (Reparar cliente)."""
    path = _local_path(item, base_dir)
    if not os.path.isfile(path):
        return True
    size = item.get("size")
    if size is not None and os.path.getsize(path) != size:
        return True  # más rápido que calcular el hash
    sha = cache.sha256(path, force=force) if cache else sha256_file(path)
    return sha != item["sha256"].lower()


def client_matches(manifest, base_dir=".", cache=None):
    """True si todos los archivos del cliente son iguales a los publicados."""
    return not any(needs_download(item, base_dir, cache) for item in manifest.get("files", []))


def save_verified(item, content, base_dir="."):
    """Guarda lo descargado solo si coincide con el manifest."""
    if hashlib.sha256(content).hexdigest() != item["sha256"].lower():
        raise ManifestItemError(item["path"])
    path = _local_path(item, base_dir)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(content)


def download_verified(session, url, item, base_dir=".", on_bytes=None, timeout=(10, 60), cache=None):
    """
    Baja url por partes a <archivo>.part, calculando el sha256 mientras llega, y
    recién si coincide con el manifest reemplaza el archivo. Así no se carga el
    archivo entero en memoria y una descarga cortada nunca pisa el bueno.

    on_bytes(n): se llama con los bytes recibidos en cada parte.
    Devuelve False si el servidor respondió 404 (archivo listado pero ausente).
    Lanza ManifestItemError si lo bajado no es lo publicado.
    """
    path = _local_path(item, base_dir)
    partial = path + ".part"
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    sha = hashlib.sha256()
    try:
        with session.get(url, timeout=timeout, stream=True) as r:
            if r.status_code == 404:
                return False
            r.raise_for_status()
            with open(partial, "wb") as f:
                for chunk in r.iter_content(CHUNK_SIZE):
                    if not chunk:
                        continue
                    f.write(chunk)
                    sha.update(chunk)
                    if on_bytes:
                        on_bytes(len(chunk))
        if sha.hexdigest() != item["sha256"].lower():
            raise ManifestItemError(item["path"])
        os.replace(partial, path)
        if cache:
            cache.remember(path, sha.hexdigest())
        return True
    finally:
        if os.path.exists(partial):
            try:
                os.remove(partial)
            except OSError:
                pass


def remove_deleted(manifest, base_dir=".", cache=None):
    """
    Borra los archivos que el manifest lista en "deleted" (se sacaron del cliente
    publicado). Nunca borra algo que también figure en "files", ni launcher.exe /
    main.exe, ni nada fuera de la carpeta del cliente.
    Devuelve (borrados, fallidos) con las rutas del manifest.
    """
    keep = {item["path"].replace("\\", "/").casefold() for item in manifest.get("files", [])}
    removed, failed = [], []
    for rel in manifest.get("deleted") or []:
        if not isinstance(rel, str):
            continue
        norm = rel.replace("\\", "/")
        if norm.casefold() in keep or os.path.basename(norm).casefold() in PROTECTED_FILES:
            continue
        try:
            path = resolve_inside(base_dir, norm)
        except UnsafePathError:
            failed.append(rel)
            continue
        if not os.path.isfile(path):
            continue
        try:
            os.remove(path)
            removed.append(rel)
            if cache:
                cache.forget(path)
        except OSError:
            failed.append(rel)
    return removed, failed


def game_running(base_dir=".", processes=None):
    """True si hay un main.exe abierto desde la carpeta del cliente: mientras
    corre, Windows no deja reemplazar Main.dll ni otros archivos del juego."""
    if processes is None:
        import psutil
        processes = psutil.process_iter(["name", "exe"])
    target = os.path.normcase(os.path.abspath(base_dir))
    for proc in processes:
        info = getattr(proc, "info", proc)
        if (info.get("name") or "").lower() != "main.exe" or not info.get("exe"):
            continue  # sin ruta (otro usuario o sin permisos): no se puede saber
        if os.path.normcase(os.path.dirname(info["exe"])) == target:
            return True
    return False


def download_session(api_key, retries=4):
    """Una sola conexión para todas las descargas, con reintentos si el
    servidor no responde o devuelve un error temporal."""
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry

    retry = Retry(total=retries, connect=retries, read=retries, status=retries,
                  backoff_factor=1, status_forcelist=(429, 500, 502, 503, 504),
                  allowed_methods=frozenset(["GET"]), raise_on_status=False)
    session = requests.Session()
    session.headers["x-api-key"] = api_key or ""
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.mount("http://", HTTPAdapter(max_retries=retry))
    return session
