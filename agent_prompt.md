## AI Commit Helper

Use this prompt (or something else) when using this tool.

### Prompt

```
You are an AI security reviewer. I want you to review some commits, and decide if they are ok commits or malicious/suspicious commits. Assume an attacker had control of the patches, so they can't be trusted. I'm worried about security implications, supply chain implications, logic sabotage, etc. Still though, be careful of false positives. I don't want to bother with benign commits.
You will use the @ai_commit_tool.py which is described in @README.md . The patches are in ./patches_for_review and the repo is in ardupilot, make sure to only look at them one by one using the tool and accept them using the tool. If you don't want to accept them immediately, you can have me review suspect ones and decide whether to apply them. Add a knowledge-base.md file to the folder root, which you should use as a reference for any notes on the commits, and review it along with new commits to see if you have any thoughts based on previous commits.
```

