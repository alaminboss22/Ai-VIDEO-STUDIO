import io
import zipfile
import pytest
from app.skills.importer import import_skill_file

def make_zip(entries):
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,"w",zipfile.ZIP_DEFLATED) as archive:
        for name,content in entries:
            archive.writestr(name,content)
    return buffer.getvalue()

def test_import_markdown_file():
    slug,name,content=import_skill_file("Storyboard Director.md",b"name: Film Director\n\nCreate a storyboard.")
    assert slug=="storyboard-director"
    assert name=="Film Director"
    assert "Create a storyboard" in content

def test_import_zip_with_nested_skill_md():
    payload=make_zip([("bundle/SKILL.md","name: Animation Helper\n\nAnimate scenes.")])
    slug,name,content=import_skill_file("animation-helper.zip",payload)
    assert slug=="animation-helper"
    assert name=="Animation Helper"
    assert "Animate scenes" in content

def test_reject_zip_without_skill_md():
    with pytest.raises(ValueError,match="exactly one SKILL.md"):
        import_skill_file("bad.zip",make_zip([("README.md","not a skill")]))

def test_reject_path_traversal():
    with pytest.raises(ValueError,match="unsafe path"):
        import_skill_file("bad.zip",make_zip([("../SKILL.md","unsafe")]))

def test_reject_invalid_utf8():
    with pytest.raises(ValueError,match="UTF-8"):
        import_skill_file("bad.md",b"\xff\xfe")
