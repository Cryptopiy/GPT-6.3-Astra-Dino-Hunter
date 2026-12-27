import unreal, os, runpy
_cl = unreal.SystemLibrary.get_command_line()
if "-UedServer" in _cl:
    _root = os.path.abspath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())).replace("\\", "/").split("/Work/sb/")[0]
    runpy.run_path(_root + "/Scripts/ue/ued_server.py", run_name="ued_server")
