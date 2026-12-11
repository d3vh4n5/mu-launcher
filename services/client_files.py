"""
Compara los archivos del cliente con el manifest publicado. Sin interfaz ni red.
Las rutas del manifest son relativas a la carpeta del cliente.
"""
import hashlib
import os


class ManifestItemError(Exception):
    """El archivo descargado no es el que dice el manifest."""


def _local_path(item, base_dir):
    return os.path.join(base_dir, os.path.normpath(item["path"]))


def sha256_file(path):
    sha = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def needs_download(item, base_dir="."):
    """True si el archivo falta o es distinto del publicado."""
    path = _local_path(item, base_dir)
    if not os.path.isfile(path):
        return True
    size = item.get("size")
    if size is not None and os.path.getsize(path) != size:
        return True  # más rápido que calcular el hash
    return sha256_file(path) != item["sha256"].lower()


def client_matches(manifest, base_dir="."):
    """True si todos los archivos del cliente son iguales a los publicados."""
    return not any(needs_download(item, base_dir) for item in manifest.get("files", []))


def save_verified(item, content, base_dir="."):
    """Guarda lo descargado solo si coincide con el manifest."""
    if hashlib.sha256(content).hexdigest() != item["sha256"].lower():
        raise ManifestItemError(item["path"])
    path = _local_path(item, base_dir)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(content)
