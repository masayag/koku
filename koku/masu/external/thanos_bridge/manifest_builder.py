import logging
import uuid
from datetime import datetime
from datetime import timezone

LOG = logging.getLogger(__name__)

THANOS_BRIDGE_VERSION = "thanos-bridge:1.0.0"


def build_manifest(cluster_id, window_start, window_end, csv_filenames):
    manifest_uuid = uuid.uuid4()

    return {
        "uuid": str(manifest_uuid),
        "cluster_id": cluster_id,
        "version": THANOS_BRIDGE_VERSION,
        "date": datetime.now(tz=timezone.utc).isoformat(),
        "files": csv_filenames,
        "start": window_start.isoformat(),
        "end": window_end.isoformat(),
        "certified": False,
        "daily_reports": True,
        "cr_status": {
            "source": {"source_type": "thanos_bridge"},
        },
    }
