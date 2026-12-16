from compute_atlas.etl.loaders.base import LoadContext, Loader
from compute_atlas.etl.loaders.cloud_regions import CloudRegions
from compute_atlas.etl.loaders.epoch_data_centers import EpochDataCenters
from compute_atlas.etl.loaders.epoch_gpu_clusters import EpochGpuClusters

LOADERS: dict[str, type[Loader]] = {
    loader.key: loader for loader in (EpochDataCenters, EpochGpuClusters, CloudRegions)
}

__all__ = ["LOADERS", "LoadContext", "Loader"]
