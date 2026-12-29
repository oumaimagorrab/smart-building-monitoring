import logging
from datetime import datetime, timezone

from pymongo import MongoClient
from pymongo.errors import PyMongoError

from config import Config

logger = logging.getLogger(__name__)
client = MongoClient(Config.MONGO_URI, serverSelectionTimeoutMS=Config.MONGO_TIMEOUT_MS,
                     timeoutMS=Config.MONGO_TIMEOUT_MS, tz_aware=True, connect=False)
db = client[Config.MONGO_DATABASE]
uploads_collection = db["uploads"]
searches_collection = db["search_history"]
RECENT_FIRST = [("date", -1), ("_id", -1)]


def check_connection(log):
    try:
        client.admin.command("ping")
    except PyMongoError as error:
        log.warning("Connexion MongoDB indisponible (%s).", type(error).__name__)
        return False
    log.info("Connexion MongoDB réussie.")
    try:
        for collection in (uploads_collection, searches_collection):
            collection.create_index(RECENT_FIRST)
    except PyMongoError as error:
        log.warning("Impossible de préparer les index MongoDB (%s).", type(error).__name__)
    return True


def save_upload_history(filename, logs_count, status="success", error=None, *, size_bytes=None):
    try:
        upload = {
            "filename": filename,
            "size_bytes": size_bytes,
            "date": datetime.now(timezone.utc),
            "logs_count": logs_count,
            "status": status,
            "error": error
        }

        result = uploads_collection.insert_one(upload)

        print("Historique de l'import enregistré !")
        return str(result.inserted_id)

    except PyMongoError as error:
        logger.warning("Écriture de l’historique des imports impossible (%s).", type(error).__name__)
        return None


def get_upload_history(limit=50):
    return _recent_documents(uploads_collection, limit)


def save_search_history(query, filters, total):
    searches_collection.insert_one({
        "q": query,
        "filters": filters,
        "date": datetime.now(timezone.utc),
        "total": total,
    })


def get_search_history(limit):
    return _recent_documents(searches_collection, limit)


def _recent_documents(collection, limit):
    history = []
    for document in collection.find().sort(RECENT_FIRST).limit(limit):
        document["_id"] = str(document["_id"])
        date = document["date"]
        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        document["date"] = date.isoformat()
        history.append(document)
    return history
