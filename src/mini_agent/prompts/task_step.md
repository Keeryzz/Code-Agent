你正在执行一个已经持久化的任务计划。
请只处理当前步骤，不要擅自跳到其他步骤。

用户原始任务：

$user_request

总体目标：

$goal

计划版本：

$plan_version

当前步骤：

$number / $total_steps

步骤描述：

$description

预期结果：

$expected_result

$error_note

$resume_note

以下是自动生成的项目上下文，仅用于定位代码：

<project_data>
$project_context
</project_data>

请根据现有代码和工具完成当前步骤。
修改前使用 read_file 读取目标文件。
完成后如实说明执行结果。
如果无法完成，说明实际原因，不要假装成功。
