# Git 常用命令

## 撤销与回退

- 撤销工作区修改（还没 add）：`git checkout -- 文件名`，或新版写法 `git restore 文件名`。
- 撤销暂存（已 add 未 commit）：`git reset HEAD 文件名`，或 `git restore --staged 文件名`。
- 撤销上一次 commit：`git reset --soft HEAD~1` 保留改动并停留在暂存区；`git reset HEAD~1`（默认 mixed）保留改动但退回未暂存状态；`git reset --hard HEAD~1` 直接丢弃改动，慎用。
- 已经推送到远端的提交不要 reset 改写历史，改用 `git revert 提交号` 生成一条内容相反的提交，历史安全且可追溯。
- 只修改最后一次提交的说明或补充遗漏文件：`git commit --amend`。
- 误操作后找回任何历史状态：`git reflog` 记录了 HEAD 的全部移动轨迹，先找到目标提交号，再 `git reset --hard 提交号` 回到那个状态。

## 分支与合并

- 新建并切换分支：`git switch -c 分支名`（旧写法 `git checkout -b 分支名`）。
- 合并分支：`git merge 分支名` 会生成合并提交、保留分叉历史；`git rebase 分支名` 把当前分支的提交重放到目标分支之后，历史变成一条直线。绝对不要对已推送的公共分支执行 rebase。
- 冲突解决三步：手动编辑冲突文件 → `git add` 标记已解决 → `git commit` 完成合并（rebase 场景改为 `git rebase --continue`）。

## 查看与暂存

- `git log --oneline --graph` 查看简洁的分支历史图。
- `git blame 文件名` 逐行查看每行代码由哪次提交、谁、什么时候写入。
- `git stash` 临时收走全部未提交改动，`git stash pop` 恢复，适合中途需要紧急切分支的场景。
- `git ls-files` 列出被 git 跟踪的文件，常用来确认某文件是否进了版本库。
