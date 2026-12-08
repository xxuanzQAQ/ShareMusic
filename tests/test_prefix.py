"""命令前缀测试"""

from ShareMusic.sharemusic_config.prefix import PREFIXES, COMMAND_PREFIX, cmd, is_command


def test_prefix_values():
    assert COMMAND_PREFIX == "#"
    assert PREFIXES == ["#", ""]
    assert cmd("点歌 晴天") == "#点歌 晴天"


def test_is_command():
    assert is_command("#点歌")
    assert is_command("#听1")
    assert not is_command("点歌")
    assert not is_command("晴天")
