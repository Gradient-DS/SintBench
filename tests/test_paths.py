from sintbench import paths


def test_root_is_the_repository():
    assert (paths.ROOT / "pyproject.toml").is_file()


def test_benchmark_files_exist():
    assert paths.CHALLENGES_PATH.is_file()
    assert paths.MODELS_PATH.is_file()
    assert (paths.LABELS_DIR / "rhyme_pairs.csv").is_file()


def test_folders_hang_off_the_root():
    for path in (paths.BENCHMARK_DIR, paths.DATA_DIR, paths.RESULTS_DIR):
        assert path.parent == paths.ROOT
    assert paths.PRIVATE_DIR.parent == paths.DATA_DIR
    assert paths.CACHE_DIR.parent == paths.RESULTS_DIR
