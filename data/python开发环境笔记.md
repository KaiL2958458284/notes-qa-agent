# Python 开发环境笔记

## 虚拟环境与执行策略（Windows）

Python 官方安装器创建虚拟环境时会带 activate.ps1 脚本，但 Windows 客户端的 PowerShell 执行策略默认接近 Restricted，直接运行 .ps1 会被拒绝。激活虚拟环境有三种绕法：其一，完全不激活，直接调用 .venv\Scripts\python.exe 运行脚本和 -m pip 安装依赖，效果等价且不改任何系统设置；其二，Set-ExecutionPolicy -Scope CurrentUser RemoteSigned，只放行本机生成的脚本、联网下载的脚本仍需可信签名，永久生效且不需要管理员权限；其三，在 cmd 里跑 activate.bat，批处理文件不受 PowerShell 执行策略约束。另外用 setx 设置的用户环境变量只对新开的终端生效，而且值里未展开的 %PATH% 会被原样写入字面量存进注册表，造成路径污染，修复只能删掉该变量重新设置。

## 可变默认参数陷阱

def f(x, acc=[]) 这种写法里，默认的空列表在函数定义那一刻只创建一次，之后所有调用共享同一个列表对象，多次调用会不断往同一个列表里追加数据。正确写法是默认值用 None，函数体内再写 acc = [] if acc is None else acc。根因是函数对象的 __defaults__ 属性在定义时就把那个列表实例固化了，"默认参数不是每次调用新建"这条规则在可变对象上才会暴露成 bug。

## 读 .env 文件的两个坑

python-dotenv 的 load_dotenv() 默认从当前工作目录逐级向上查找文件名为 .env 的文件，名字不同（比如 qa-agent.env）根本不会被读取。Windows PowerShell 5.1 用重定向或 Out-File 生成的文本默认带 UTF-8 BOM，BOM 会让第一行变量名带上隐藏字符导致解析失败，保存时要选择不带 BOM 的 UTF-8。另外 load_dotenv() 默认不覆盖已存在的环境变量——手动 $env:VAR 设置的值会压过 .env 里的内容，调试时容易误以为 .env 已生效，验证时应该新开一个干净终端测试。
