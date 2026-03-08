import logging

from api.provider.models import Provider
from api.provider.models import Sources

LOG = logging.getLogger(__name__)


class ClusterInfo:
    def __init__(self, cluster_id, org_id, provider_uuid, source_id, schema_name):
        self.cluster_id = cluster_id
        self.org_id = org_id
        self.provider_uuid = provider_uuid
        self.source_id = source_id
        self.schema_name = schema_name


def get_active_ocp_clusters():
    active_clusters = []
    sources = (
        Sources.objects.select_related("provider", "provider__authentication", "provider__customer")
        .filter(
            provider__type=Provider.PROVIDER_OCP,
            pending_delete=False,
            paused=False,
        )
        .exclude(provider__authentication__credentials__cluster_id__isnull=True)
        .exclude(provider__authentication__credentials__cluster_id="")
    )

    for source in sources:
        provider = source.provider
        if not provider or not provider.authentication:
            continue

        cluster_id = provider.authentication.credentials.get("cluster_id", "")
        if not cluster_id:
            continue

        schema_name = provider.customer.schema_name if provider.customer else ""
        active_clusters.append(
            ClusterInfo(
                cluster_id=cluster_id,
                org_id=source.org_id,
                provider_uuid=str(provider.uuid),
                source_id=source.source_id,
                schema_name=schema_name,
            )
        )

    LOG.info(f"Found {len(active_clusters)} active OCP clusters for Thanos Bridge")
    return active_clusters
