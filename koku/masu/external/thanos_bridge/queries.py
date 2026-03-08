from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field


@dataclass(frozen=True)
class ValueConfig:
    val_name: str = ""
    method: str = ""
    transformed_name: str = ""


@dataclass(frozen=True)
class QueryDefinition:
    name: str
    promql: str
    metric_key: dict[str, str] = field(default_factory=dict)
    metric_key_regex: dict[str, str] = field(default_factory=dict)
    row_key: list[str] = field(default_factory=list)
    value_config: ValueConfig | None = None


NODE_QUERIES: list[QueryDefinition] = [
    QueryDefinition(
        name="node-allocatable-cpu-cores",
        promql=(
            "kube_node_status_allocatable{resource='cpu'}"
            " * on(node) group_left(provider_id)"
            " max by (node, provider_id) (kube_node_info)"
        ),
        metric_key={"node": "node", "provider_id": "provider_id"},
        value_config=ValueConfig(
            method="max",
            transformed_name="node-allocatable-cpu-core-seconds",
        ),
    ),
    QueryDefinition(
        name="node-allocatable-memory-bytes",
        promql=(
            "kube_node_status_allocatable{resource='memory'}"
            " * on(node) group_left(provider_id)"
            " max by (node, provider_id) (kube_node_info)"
        ),
        metric_key={"node": "node", "provider_id": "provider_id"},
        value_config=ValueConfig(
            method="max",
            transformed_name="node-allocatable-memory-byte-seconds",
        ),
    ),
    QueryDefinition(
        name="node-capacity-cpu-cores",
        promql=(
            "kube_node_status_capacity{resource='cpu'}"
            " * on(node) group_left(provider_id)"
            " max by (node, provider_id) (kube_node_info)"
        ),
        metric_key={"node": "node", "provider_id": "provider_id"},
        value_config=ValueConfig(
            method="max",
            transformed_name="node-capacity-cpu-core-seconds",
        ),
    ),
    QueryDefinition(
        name="node-capacity-memory-bytes",
        promql=(
            "kube_node_status_capacity{resource='memory'}"
            " * on(node) group_left(provider_id)"
            " max by (node, provider_id) (kube_node_info)"
        ),
        metric_key={"node": "node", "provider_id": "provider_id"},
        value_config=ValueConfig(
            method="max",
            transformed_name="node-capacity-memory-byte-seconds",
        ),
    ),
    QueryDefinition(
        name="node-role",
        promql="kube_node_role",
        metric_key={"node": "node", "node-role": "role"},
    ),
    QueryDefinition(
        name="node-labels",
        promql="kube_node_labels",
        metric_key_regex={"node_labels": "label_*"},
    ),
]

VOLUME_QUERIES: list[QueryDefinition] = [
    QueryDefinition(
        name="persistentvolume-pod-info",
        promql=(
            "kube_pod_spec_volumes_persistentvolumeclaims_info"
            " * on(persistentvolumeclaim, namespace) group_left(volumename)"
            " max by(namespace, persistentvolumeclaim, volumename)"
            " (kube_persistentvolumeclaim_info{volumename != ''})"
        ),
        metric_key={"namespace": "namespace", "pod": "pod"},
        row_key=["volumename"],
    ),
    QueryDefinition(
        name="persistentvolumeclaim-capacity-bytes",
        promql="kube_persistentvolume_capacity_bytes{persistentvolume != ''}",
        row_key=["persistentvolume"],
        value_config=ValueConfig(
            method="max",
            transformed_name="persistentvolumeclaim-capacity-byte-seconds",
        ),
    ),
    QueryDefinition(
        name="persistentvolumeclaim-request-bytes",
        promql=(
            "kube_persistentvolumeclaim_resource_requests_storage_bytes"
            " * on(persistentvolumeclaim, namespace) group_left(volumename)"
            " max by(namespace, persistentvolumeclaim, volumename)"
            " (kube_persistentvolumeclaim_info{volumename != ''})"
        ),
        row_key=["volumename"],
        value_config=ValueConfig(
            method="max",
            transformed_name="persistentvolumeclaim-request-byte-seconds",
        ),
    ),
    QueryDefinition(
        name="persistentvolumeclaim-usage-bytes",
        promql=(
            "kubelet_volume_stats_used_bytes"
            " * on(persistentvolumeclaim, namespace) group_left(volumename)"
            " max by(namespace, persistentvolumeclaim, volumename)"
            " (kube_persistentvolumeclaim_info{volumename != ''})"
        ),
        metric_key={"node": "node"},
        row_key=["volumename"],
        value_config=ValueConfig(
            method="sum",
            transformed_name="persistentvolumeclaim-usage-byte-seconds",
        ),
    ),
    QueryDefinition(
        name="persistentvolume-labels",
        promql=(
            "kube_persistentvolume_labels"
            " * on(persistentvolume, namespace)"
            " group_left(storageclass, csi_driver, csi_volume_handle)"
            " max by(namespace, persistentvolume, storageclass, csi_driver, csi_volume_handle)"
            " (kube_persistentvolume_info)"
        ),
        metric_key={
            "storageclass": "storageclass",
            "persistentvolume": "persistentvolume",
            "csi_driver": "csi_driver",
            "csi_volume_handle": "csi_volume_handle",
        },
        metric_key_regex={"persistentvolume_labels": "label_*"},
        row_key=["persistentvolume"],
    ),
    QueryDefinition(
        name="persistentvolumeclaim-labels",
        promql=(
            "kube_persistentvolumeclaim_labels"
            " * on(persistentvolumeclaim, namespace) group_left(volumename)"
            " max by(namespace, persistentvolumeclaim, volumename)"
            " (kube_persistentvolumeclaim_info{volumename != ''})"
        ),
        metric_key={
            "namespace": "namespace",
            "persistentvolumeclaim": "persistentvolumeclaim",
        },
        metric_key_regex={"persistentvolumeclaim_labels": "label_"},
        row_key=["volumename"],
    ),
]

_POD_VALUE_METRIC_KEY: dict[str, str] = {
    "pod": "pod",
    "namespace": "namespace",
    "node": "node",
}

_POD_ROW_KEY: list[str] = ["pod", "namespace"]

POD_QUERIES: list[QueryDefinition] = [
    QueryDefinition(
        name="pod-limit-cpu-cores",
        promql=(
            "sum by (pod, namespace, node)"
            " (kube_pod_container_resource_limits"
            "{pod!='', namespace!='', node!='', resource='cpu'}"
            " * on(pod, namespace) group_left"
            " max by (pod, namespace)"
            " (kube_pod_status_phase{phase='Running'}))"
        ),
        metric_key=_POD_VALUE_METRIC_KEY,
        row_key=_POD_ROW_KEY,
        value_config=ValueConfig(
            method="sum",
            transformed_name="pod-limit-cpu-core-seconds",
        ),
    ),
    QueryDefinition(
        name="pod-limit-memory-bytes",
        promql=(
            "sum by (pod, namespace, node)"
            " (kube_pod_container_resource_limits"
            "{pod!='', namespace!='', node!='', resource='memory'}"
            " * on(pod, namespace) group_left"
            " max by (pod, namespace)"
            " (kube_pod_status_phase{phase='Running'}))"
        ),
        metric_key=_POD_VALUE_METRIC_KEY,
        row_key=_POD_ROW_KEY,
        value_config=ValueConfig(
            method="sum",
            transformed_name="pod-limit-memory-byte-seconds",
        ),
    ),
    QueryDefinition(
        name="pod-request-cpu-cores",
        promql=(
            "sum by (pod, namespace, node)"
            " (kube_pod_container_resource_requests"
            "{pod!='', namespace!='', node!='', resource='cpu'}"
            " * on(pod, namespace) group_left"
            " max by (pod, namespace)"
            " (kube_pod_status_phase{phase='Running'}))"
        ),
        metric_key=_POD_VALUE_METRIC_KEY,
        row_key=_POD_ROW_KEY,
        value_config=ValueConfig(
            method="sum",
            transformed_name="pod-request-cpu-core-seconds",
        ),
    ),
    QueryDefinition(
        name="pod-request-memory-bytes",
        promql=(
            "sum by (pod, namespace, node)"
            " (kube_pod_container_resource_requests"
            "{pod!='', namespace!='', node!='', resource='memory'}"
            " * on(pod, namespace) group_left"
            " max by (pod, namespace)"
            " (kube_pod_status_phase{phase='Running'}))"
        ),
        metric_key=_POD_VALUE_METRIC_KEY,
        row_key=_POD_ROW_KEY,
        value_config=ValueConfig(
            method="sum",
            transformed_name="pod-request-memory-byte-seconds",
        ),
    ),
    QueryDefinition(
        name="pod-usage-cpu-cores",
        promql=(
            "sum by (pod, namespace, node)"
            " (rate(container_cpu_usage_seconds_total"
            "{container!='', container!='POD', pod!='', namespace!='', node!=''}[15m]))"
        ),
        metric_key=_POD_VALUE_METRIC_KEY,
        row_key=_POD_ROW_KEY,
        value_config=ValueConfig(
            method="sum",
            transformed_name="pod-usage-cpu-core-seconds",
        ),
    ),
    QueryDefinition(
        name="pod-usage-memory-bytes",
        promql=(
            "sum by (pod, namespace, node)"
            " (container_memory_usage_bytes"
            "{container!='', container!='POD', pod!='', namespace!='', node!=''})"
        ),
        metric_key=_POD_VALUE_METRIC_KEY,
        row_key=_POD_ROW_KEY,
        value_config=ValueConfig(
            method="sum",
            transformed_name="pod-usage-memory-byte-seconds",
        ),
    ),
    QueryDefinition(
        name="pod-labels",
        promql=(
            "kube_pod_labels{namespace!='',pod!=''}"
            " * on(pod, namespace) group_left"
            " max by (pod, namespace)"
            " (kube_pod_status_phase{phase='Running'})"
        ),
        metric_key={"pod": "pod", "namespace": "namespace"},
        metric_key_regex={"pod_labels": "label_*"},
        row_key=_POD_ROW_KEY,
    ),
]

_VM_VALUE_METRIC_KEY: dict[str, str] = {
    "name": "name",
    "namespace": "namespace",
}

_VM_ROW_KEY: list[str] = ["name", "namespace"]

VM_QUERIES: list[QueryDefinition] = [
    QueryDefinition(
        name="vm_cpu_limit_cores",
        promql=(
            "sum by (name, namespace)"
            " (kubevirt_vm_resource_limits{name!='', namespace!='', resource='cpu'})"
            " * on (name, namespace) group_left"
            " max by (name, namespace)"
            " (kubevirt_vmi_info{phase='running'})"
        ),
        metric_key=_VM_VALUE_METRIC_KEY,
        row_key=_VM_ROW_KEY,
        value_config=ValueConfig(
            method="max",
            transformed_name="vm_cpu_limit_core_seconds",
        ),
    ),
    QueryDefinition(
        name="vm_cpu_request_cores",
        promql=(
            "sum by (name, namespace)"
            " (kubevirt_vm_resource_requests"
            "{name!='', namespace!='', resource='cpu', unit='cores'})"
            " * on (name, namespace) group_left"
            " max by (name, namespace)"
            " (kubevirt_vmi_info{phase='running'})"
        ),
        metric_key=_VM_VALUE_METRIC_KEY,
        row_key=_VM_ROW_KEY,
        value_config=ValueConfig(
            method="max",
            transformed_name="vm_cpu_request_core_seconds",
        ),
    ),
    QueryDefinition(
        name="vm_cpu_request_sockets",
        promql=(
            "sum by (name, namespace)"
            " (kubevirt_vm_resource_requests"
            "{name!='', namespace!='', resource='cpu', unit='sockets'})"
            " * on (name, namespace) group_left"
            " max by (name, namespace)"
            " (kubevirt_vmi_info{phase='running'})"
        ),
        metric_key=_VM_VALUE_METRIC_KEY,
        row_key=_VM_ROW_KEY,
        value_config=ValueConfig(
            method="max",
            transformed_name="vm_cpu_request_socket_seconds",
        ),
    ),
    QueryDefinition(
        name="vm_cpu_request_threads",
        promql=(
            "sum by (name, namespace)"
            " (kubevirt_vm_resource_requests"
            "{name!='', namespace!='', resource='cpu', unit='threads'})"
            " * on (name, namespace) group_left"
            " max by (name, namespace)"
            " (kubevirt_vmi_info{phase='running'})"
        ),
        metric_key=_VM_VALUE_METRIC_KEY,
        row_key=_VM_ROW_KEY,
        value_config=ValueConfig(
            method="max",
            transformed_name="vm_cpu_request_thread_seconds",
        ),
    ),
    QueryDefinition(
        name="vm_cpu_usage",
        promql=(
            "sum by (name, namespace)"
            " (rate(kubevirt_vmi_cpu_usage_seconds_total"
            "{name!='', namespace!=''}[15m]))"
            " * on (name, namespace) group_left"
            " max by (name, namespace)"
            " (kubevirt_vmi_info{phase='running'})"
        ),
        metric_key=_VM_VALUE_METRIC_KEY,
        row_key=_VM_ROW_KEY,
        value_config=ValueConfig(
            method="sum",
            transformed_name="vm_cpu_usage_total_seconds",
        ),
    ),
    QueryDefinition(
        name="vm_memory_limit_bytes",
        promql=(
            "sum by (name, namespace)"
            " (kubevirt_vm_resource_limits"
            "{name!='', namespace!='', resource='memory'})"
            " * on (name, namespace) group_left"
            " max by (name, namespace)"
            " (kubevirt_vmi_info{phase='running'})"
        ),
        metric_key=_VM_VALUE_METRIC_KEY,
        row_key=_VM_ROW_KEY,
        value_config=ValueConfig(
            method="max",
            transformed_name="vm_memory_limit_byte_seconds",
        ),
    ),
    QueryDefinition(
        name="vm_memory_request_bytes",
        promql=(
            "sum by (name, namespace)"
            " (kubevirt_vm_resource_requests"
            "{name!='', namespace!='', resource='memory'})"
            " * on (name, namespace) group_left"
            " max by (name, namespace)"
            " (kubevirt_vmi_info{phase='running'})"
        ),
        metric_key=_VM_VALUE_METRIC_KEY,
        row_key=_VM_ROW_KEY,
        value_config=ValueConfig(
            method="max",
            transformed_name="vm_memory_request_byte_seconds",
        ),
    ),
    QueryDefinition(
        name="vm_memory_usage",
        promql=(
            "sum by (name, namespace)"
            " (sum_over_time(kubevirt_vmi_memory_used_bytes"
            "{name!='', namespace!=''}[15m]))"
            " * on (name, namespace) group_left"
            " max by (name, namespace)"
            " (kubevirt_vmi_info{phase='running'})"
        ),
        metric_key=_VM_VALUE_METRIC_KEY,
        row_key=_VM_ROW_KEY,
        value_config=ValueConfig(
            method="sum",
            transformed_name="vm_memory_usage_byte_seconds",
        ),
    ),
    QueryDefinition(
        name="vm_info",
        promql=(
            "sum by (name, namespace, node, os, instance_type,"
            " guest_os_name, guest_os_version_id, guest_os_arch)"
            " (kubevirt_vmi_info{phase='running'})"
            " * on(node) group_left(provider_id)"
            " max by (node, provider_id) (kube_node_info)"
        ),
        metric_key={
            "node": "node",
            "provider_id": "provider_id",
            "name": "name",
            "namespace": "namespace",
            "instance_type": "instance_type",
            "os": "os",
            "guest_os_arch": "guest_os_arch",
            "guest_os_name": "guest_os_name",
            "guest_os_version_id": "guest_os_version_id",
        },
        row_key=_VM_ROW_KEY,
        value_config=ValueConfig(
            method="sum",
            transformed_name="vm_uptime_total_seconds",
        ),
    ),
    QueryDefinition(
        name="vm_disk_allocated_size",
        promql=(
            "sum by (name, namespace, device, persistentvolumeclaim, volume_mode)"
            " (kubevirt_vm_disk_allocated_size_bytes{name!='', namespace!=''})"
            " * on (name, namespace) group_left"
            " max by (name, namespace)"
            " (kubevirt_vmi_info{phase='running'})"
        ),
        metric_key={
            "name": "name",
            "namespace": "namespace",
            "device": "device",
            "volume_mode": "volume_mode",
            "persistentvolumeclaim_name": "persistentvolumeclaim",
        },
        row_key=_VM_ROW_KEY,
        value_config=ValueConfig(
            method="max",
            transformed_name="vm_disk_allocated_size_byte_seconds",
        ),
    ),
    QueryDefinition(
        name="vm_labels",
        promql="kubevirt_vm_labels{name!='', namespace!=''}",
        metric_key=_VM_VALUE_METRIC_KEY,
        metric_key_regex={"vm_labels": "label_*"},
        row_key=_VM_ROW_KEY,
    ),
]

NAMESPACE_QUERIES: list[QueryDefinition] = [
    QueryDefinition(
        name="namespace-labels",
        promql="kube_namespace_labels",
        metric_key={"namespace": "namespace"},
        metric_key_regex={"namespace_labels": "label_*"},
        row_key=["namespace"],
    ),
]

GPU_CAPACITY_QUERIES: list[QueryDefinition] = [
    QueryDefinition(
        name="nvidia-gpu-memory-capacity-mib",
        promql=(
            "sum by (pod, namespace, node, resource, label_nvidia_com_gpu_memory)"
            " ((kube_pod_container_resource_requests"
            "{pod!='', namespace!='', node!='', resource='nvidia_com_gpu'}"
            " * on(pod, namespace) group_left"
            " max by (pod, namespace)"
            " (kube_pod_status_phase{phase='Running'}))"
            " * on(node) group_left(label_nvidia_com_gpu_memory)"
            " (max by (node, label_nvidia_com_gpu_memory) (kube_node_labels)))"
        ),
        metric_key={
            "pod": "pod",
            "namespace": "namespace",
            "node": "node",
            "vendor_name": "resource",
            "gpu_memory_capacity_mib": "label_nvidia_com_gpu_memory",
        },
        row_key=["pod", "namespace", "node"],
    ),
]

GPU_UTILIZATION_QUERIES: list[QueryDefinition] = [
    QueryDefinition(
        name="nvidia-gpu-utilization",
        promql=(
            "sum by (exported_pod, exported_namespace, Hostname, UUID, modelName)"
            " (DCGM_FI_PROF_GR_ENGINE_ACTIVE)"
            " * on(exported_pod, exported_namespace)"
            " group_left(pod, namespace)"
            " max by (exported_pod, exported_namespace, pod, namespace)"
            " (label_replace(label_replace("
            "kube_pod_status_phase{phase='Running'},"
            " 'exported_pod', '$1', 'pod', '(.*)'),"
            " 'exported_namespace', '$1', 'namespace', '(.*)'))"
        ),
        metric_key={
            "node": "Hostname",
            "namespace": "exported_namespace",
            "pod": "exported_pod",
            "gpu_uuid": "UUID",
            "model_name": "modelName",
        },
        row_key=["exported_pod", "exported_namespace", "Hostname", "UUID"],
        value_config=ValueConfig(
            method="sum",
            transformed_name="nvidia-gpu-pod-uptime-seconds",
        ),
    ),
]

COST_QUERY_GROUPS: dict[str, list[QueryDefinition]] = {
    "node": NODE_QUERIES,
    "volume": VOLUME_QUERIES,
    "pod": POD_QUERIES,
    "vm": VM_QUERIES,
    "namespace": NAMESPACE_QUERIES,
    "gpu_capacity": GPU_CAPACITY_QUERIES,
    "gpu_utilization": GPU_UTILIZATION_QUERIES,
}

ALL_COST_QUERIES: list[QueryDefinition] = [
    query
    for group in COST_QUERY_GROUPS.values()
    for query in group
]
