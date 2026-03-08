import io
import json
import logging
import tarfile
import tempfile
from pathlib import Path

import pandas as pd

LOG = logging.getLogger(__name__)


def package_reports(manifest_dict, dataframes_by_type, cluster_id):
    temp_dir = Path(tempfile.mkdtemp(prefix=f"thanos_bridge_{cluster_id}_"))
    csv_filenames = []

    for report_type, df in dataframes_by_type.items():
        if df is None or df.empty:
            continue
        filename = f"{manifest_dict['uuid']}_{report_type}.csv"
        csv_path = temp_dir / filename
        df.to_csv(csv_path, index=False)
        csv_filenames.append(filename)

    manifest_dict["files"] = csv_filenames
    manifest_path = temp_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest_dict, indent=2))

    tarball_path = temp_dir / f"{manifest_dict['uuid']}.tar.gz"
    with tarfile.open(tarball_path, "w:gz") as tar:
        tar.add(manifest_path, arcname="manifest.json")
        for filename in csv_filenames:
            tar.add(temp_dir / filename, arcname=filename)

    LOG.info(
        f"Packaged {len(csv_filenames)} CSV files into {tarball_path.name} "
        f"for cluster {cluster_id}"
    )

    return tarball_path, temp_dir
