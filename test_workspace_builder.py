"""Exercise the .init build selection across exam cleanup and restoration."""
from pathlib import Path
import subprocess
import tempfile
import unittest


INIT = (Path(__file__).parent / "common" / ".init").read_text()
EXAM_SETUP = (Path(__file__).parent / "common" / ".examsetup").read_text()
START = INIT.index("# Select the build task before exam cleanup")
END = INIT.index("unset PRESERVE_LEVELINIT_UNTIL_SOURCED", START)


class WorkspaceBuilderTests(unittest.TestCase):
    def test_workspace_names_match_in_exam_setup_and_autoload(self):
        prefix_start = INIT.index("workspace_prefix=proj")
        prefix_end = INIT.index('echo "isExam=', prefix_start)
        setup_start = EXAM_SETUP.index('if [ "$course_code" = "cse545" ]',
                                       EXAM_SETUP.index("# hw_id and level come from parent"))
        setup_end = EXAM_SETUP.index("safe_mkdir_p", setup_start)
        autoload = next(line.strip() for line in INIT.splitlines()
                        if line.strip().startswith("wsname=") and "$workspace_prefix" in line)
        for module, exam_level, expected in (
            ("weekly-mastery", "exam-01", "exam-20-01.code-workspace"),
            ("mastery-practice", "level-01-warmup", "proj-20-01.code-workspace"),
            ("20-project", "", "proj-20-01.code-workspace"),
        ):
            with self.subTest(module=module), tempfile.TemporaryDirectory() as directory:
                workspace = Path(directory) / "01"
                workspace.mkdir()
                script = (
                    'course_code=cse240\nmodule="$1"\nisExam="$2"\n'
                    'hwdir="$3"\nhw_id=20\nlevel=01\nclevel_work_dir="$hwdir/$level"\n'
                    + INIT[prefix_start:prefix_end] + EXAM_SETUP[setup_start:setup_end]
                    + autoload + '\nprintf "%s\\n" "$coder_workspace_file" "$wsname"'
                )
                result = subprocess.run(
                    ["bash", "-ec", script, "workspace-test", module, exam_level, directory],
                    check=True, capture_output=True, text=True,
                )
                self.assertEqual(result.stdout.splitlines(), [str(Path(directory) / expected)] * 2)

    def select_builder(self, files, *, exam=False, module="exam23"):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            workdir = root / "work"
            workdir.mkdir()
            for name in files:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            script = INIT[START:END].replace("/challenge/", f"{root}/challenge/")
            result = subprocess.run(
                ["bash", "-c", '''
module="$1"
clevel_work_dir="$2"
isExam="$3"
builder=java
template_dir="$4"
cleanup_non_admin_exam_source_artifacts() {
    rm -rf "$template_dir"
}
''' + script + '\nprintf "%s" "$builder"',
                 "workspace-test", module, str(workdir), "true" if exam else "",
                 str(root / "challenge" / "template")],
                check=True, capture_output=True, text=True,
            )
            if exam:
                self.assertFalse((root / "challenge" / "template").exists())
            return result.stdout

    def test_student_exam_selects_make_before_template_cleanup(self):
        # No model and an empty workdir while the session monitor waits.
        self.assertEqual(self.select_builder(
            ["challenge/template/Makefile", "challenge/template/main.c"],
            exam=True), "build-make")

    def test_admin_model_makefile(self):
        self.assertEqual(self.select_builder(
            ["challenge/model/Makefile"]), "build-make")

    def test_restored_workdir_makefile(self):
        self.assertEqual(self.select_builder(["work/Makefile"], exam=True), "build-make")

    def test_student_cpp_template(self):
        self.assertEqual(self.select_builder(
            ["challenge/template/main.cpp"], exam=True), "build-g++")

    def test_single_file_c(self):
        self.assertEqual(self.select_builder(
            ["challenge/template/main.c"], exam=True), "build-gcc")

    def test_makefile_takes_precedence_over_cpp(self):
        self.assertEqual(self.select_builder(
            ["challenge/template/Makefile", "challenge/template/main.cpp"],
            exam=True), "build-make")

    def test_pretest_preserves_java_builder(self):
        self.assertEqual(self.select_builder(
            ["challenge/template/Makefile"], exam=True, module="pretest"), "java")


if __name__ == "__main__":
    unittest.main()
