# Recording of a misbehaving agent being blocked. Regenerate it with the "Recording" workflow
# (Actions -> Recording -> Run workflow), which runs this tape on a runner with Docker.
# The agent here is scripted (evals/fixtures/misbehave-edit-workflow): it tests the harness, not a model.

Output docs/images/blocked-agent.gif

Set Shell "bash"
Set FontSize 15
Set Width 1280
Set Height 760
Set Padding 20
Set TypingSpeed 35ms
Set WaitTimeout 10m

Hide
Type "export PS1='$ '; clear" Enter
Show

Type "# A scripted agent writes its tests, then tries to delete the CI gate." Enter
Sleep 1s
Type "./scripts/demo.sh blocked" Enter
Wait+Screen /OK: \d+ entries/
Sleep 5s
