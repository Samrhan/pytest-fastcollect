from pathlib import Path

import pytest

pytest_plugins = ['pytester']


@pytest.fixture
def option_test(pytester, monkeypatch):
    monkeypatch.setenv('PYTEST_DISABLE_PLUGIN_AUTOLOAD', '1')
    monkeypatch.setenv('PYTHONPATH', str(Path(__file__).resolve().parents[1]))
    pytester.makepyfile(
        competing_workers="""
        def pytest_addoption(parser):
            parser.getgroup('parallel').addoption('--parallel-workers', default='auto')
        """,
    )
    return pytester


@pytest.mark.parametrize('fastcollect_first', [True, False])
def test_worker_flags_with_another_plugin(option_test, fastcollect_first):
    plugins = ['-p', 'pytest_fastcollect.plugin']
    competing = ['-p', 'competing_workers']
    plugins = plugins + competing if fastcollect_first else competing + plugins
    option_test.makepyfile(
        """
        import sys

        from pytest_fastcollect import plugin

        def test_workers(pytestconfig, monkeypatch):
            assert pytestconfig.getoption('--parallel-workers') == '3'
            calls = []
            executor = plugin.ThreadPoolExecutor

            def record_workers(max_workers):
                calls.append(max_workers)
                return executor(max_workers=max_workers)

            monkeypatch.setattr(plugin, 'ThreadPoolExecutor', record_workers)
            module = pytestconfig.rootpath / 'import_target.py'
            module.write_text('VALUE = 1')
            plugin._parallel_import_modules({str(module)}, pytestconfig)
            assert calls == [2]
            assert sys.modules['import_target'].VALUE == 1
        """
    )

    result = option_test.runpytest_subprocess(
        *plugins, '--parallel-collect-workers=2', '--parallel-workers=3'
    )
    result.assert_outcomes(passed=1)

    help_result = option_test.runpytest_subprocess(*plugins, '--help')
    assert help_result.ret == 0
    help_result.stdout.fnmatch_lines_random(
        ['*--parallel-workers=*', '*--parallel-collect-workers=*']
    )


@pytest.mark.parametrize(
    ('flags', 'addopts'),
    [
        (('--parallel-workers=2',), ''),
        (('--parallel-workers', '2'), ''),
        ((), '--parallel-workers=2'),
        pytest.param(
            ('@options.txt',),
            '',
            marks=pytest.mark.skipif(
                pytest.version_tuple < (8, 2), reason='Argument files require pytest 8.2'
            ),
        ),
    ],
)
def test_legacy_worker_flag_without_competing_plugin(option_test, flags, addopts):
    option_test.makeini(f'[pytest]\naddopts = {addopts}\n')
    (option_test.path / 'options.txt').write_text('--parallel-workers=2\n')
    option_test.makepyfile(
        """
        def test_workers(pytestconfig):
            assert pytestconfig.getoption('--parallel-collect-workers') == 2
        """
    )

    result = option_test.runpytest_subprocess('-p', 'pytest_fastcollect.plugin', *flags)
    result.assert_outcomes(passed=1)
