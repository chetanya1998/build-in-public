<div align="center">

<img src="docs/favicon.svg" width="64" height="64" alt="">

# Build Your Product in Public

### Your personal build-in-public content strategist, living in your repo.

It logs what you build with your coding agents, captures the moments you approve,<br>
finds the trends nearest to your project and today's work,<br>
and sends you a daily gist with posts to choose from.<br>
Across all your projects, on macOS, Windows and Linux.

[![tests](https://github.com/chetanya1998/build-in-public/actions/workflows/test.yml/badge.svg)](https://github.com/chetanya1998/build-in-public/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)
![Works with](https://img.shields.io/badge/works%20with-Claude%20Code%20·%20Codex%20·%20Antigravity-6E56CF)
![Runs on](https://img.shields.io/badge/runs%20on-macOS%20·%20Windows%20·%20Linux-555)
![Never auto-posts](https://img.shields.io/badge/auto--posting-never-success)

**[🌐 Website](https://chetanya1998.github.io/build-in-public/)** · [Get started](#-getting-started) · [How your day works](#-how-your-day-works) · [Captures](#-captures-only-with-your-ok) · [Daily gist](#-the-daily-gist) · [Posts on GitHub](#-your-posts-on-github) · [All your projects](#-across-all-your-projects-optional) · [Reminders](#-reminders-when-you-go-quiet) · [Privacy](#-privacy)

</div>

---

> **You ship something real almost every day, then post nothing.**
> You forget what you did, or you can't see why anyone would care.

Build Your Product in Public lives in your project. While you code with **Claude Code, Codex or Antigravity**, it keeps a log of what you built and why. When something is worth showing, it asks before capturing your terminal or browser. At the time you choose, it searches the internet for the conversations closest to your project and that day's work, and sends you a gist with a list of suggested posts. You pick one, it writes the post with a real anecdote from your day, and you review it and post it yourself.

**It never posts for you.**

Working on many projects? The optional [`buildinpublic` CLI](#-across-all-your-projects-optional) also keeps a private journal of **every** AI coding session in **every** project, on macOS, Windows and Linux, and [nudges you](#-reminders-when-you-go-quiet) when a couple of days pass without a post.

## 🌅 How your day works

```mermaid
flowchart LR
    A["You code with<br>your agent"] --> B["Log<br>what, why, struggle"]
    A --> C{"Worth showing?"}
    C -->|you say yes| D["Capture<br>terminal or browser"]
    C -->|skip| A
    B --> E["At your time:<br>digest + web trends"]
    D --> E
    E --> F["Gist: notification<br>+ optional email"]
    F --> G["You pick a post"]
    G --> H["Draft, you review"]
    H --> J["Commit: post + image<br>on GitHub"]
    J --> I((You post))
```

| When | What happens |
|---|---|
| **While you code** | After each meaningful task, your agent adds a short entry to today's log: what, why, how, the struggle and the result, with the exact anecdote (the error, the wrong guess, the fix). |
| **When something's worth showing** | Tests going green after a fight, a benchmark, a new screen in a Playwright test: your agent asks *"Capture this for today's story? 1) terminal output 2) browser screenshot 3) skip"*. Nothing is captured without a yes. |
| **At the time you chose** | It reads the day's agent sessions, git history, log and approved captures, searches the web for the trends nearest to your project and today's work, and writes the brief. |
| **Then** | You get a desktop notification with the gist, and an email too if you gave an address: the day in one line, what you shipped, and **5 to 7 suggested posts**. |
| **When you're ready** | Say *"review my posts"* or *"write post 2"*. Your agent drafts it for your platform, and you revise and approve it. |
| **When you commit** | If sharing is on, your approved posts and their images go into the commit. Push, then open them on GitHub from any device, copy, and post. |

## 📸 Captures, only with your OK

<div align="center">
<img src="docs/terminal-capture.png" alt="A terminal capture rendered as a clean terminal window image" width="640">
</div>

| Capture | What's saved |
|---|---|
| **Terminal** | The command's output, redacted, as text for the story and as a terminal-window image like the one above for the post. It can run the command or use output you already have. |
| **Browser** | A screenshot of a page in your running app, on desktop and optionally mobile, with your local Playwright. |
| **Agent screenshots** | Screenshots your agents took during browser tests (Playwright MCP, test reports, Antigravity) are only *candidates*. You approve or reject each one. |

Posts only ever use approved captures. Turn capturing off with `"capture": "off"` in `.buildinpublic/config.json`.

## 📬 The daily gist

At the time you set (`brief_time`, for example 19:00), you get:

- **A desktop notification** with the day's headline.
- **An email (optional)** with the day in one line, what you shipped and the numbered list of suggested posts, with the full brief attached. **All it needs is your address:** no password, no mail server. On macOS it's sent through Apple Mail from the account you already use there. On Linux it goes through your system's `sendmail`.

**Each suggested post is written out, ready to post.** In the email it comes first, in a box you can select, with a **Copy post** button and its length against the platform's limit, and the screenshot to attach under it.

Before the email goes out, `brief_check.py` holds every post to its platform's limit (X: 280 characters a post; LinkedIn: 3,000 characters, 300 words, and a hook short enough to show above "...see more"), and opens every link. A link that doesn't load is flagged at the top of the email. Change the limits with `"post_limits"` in `.buildinpublic/config.json`, for example `{"linkedin": {"chars": 3000, "words": 250}}`.

The Copy post button opens a small page on this project's site that copies the post. The post travels in the link's `#` part, which browsers never send to the server. Set `"copy_page": ""` in `config.json` to leave the button out.

**It comes even when your agent can't run.** If the agent is signed out, out of credits, stuck (it's stopped after `agent_timeout_minutes`, default 30) or not set up, the posts are written without it from that day's sessions, commits and articles, and the email says so at the top. Every gist is also saved on your computer exactly as emailed: `.buildinpublic/daily/<date>/gist.html`, with every day listed in `.buildinpublic/daily/index.html`.

**The trends come from your project and your day.** Searches are built from three places: today's log entries and commits, the topics you gave during setup, and your stack (read from `package.json`, `requirements.txt`, `pyproject.toml`, `go.mod`, `Cargo.toml` or `Gemfile`). The script checks Hacker News, Reddit, GitHub and dev.to. Then your agent searches the web for what people are discussing on X, LinkedIn and in the news this week. A strong story with no trend beats a forced tie-in.

## 🐙 Your posts on GitHub

Turn on sharing during setup (or run `init.sh --share`), and every commit you make also carries the posts you **approved**, with the images they attach:

```
.buildinpublic/posts/
├── README.md                          ← one page: each post's text and image, newest first
├── 2026-10-22-x-ci-lives-in-utc.md
└── images/3ca93f-terminal-npm-run-bench.png
```

Push as usual, then open `.buildinpublic/posts/README.md` on GitHub, on your laptop or your phone, and copy the post with its image. Suggested posts you haven't approved are never added. If you've set up the email, the gist links to this page.

> **Public repo?** Then anyone can read the shared posts and see their images. Setup checks with you first, and `BIP_SKIP_SHARE=1 git commit …` skips sharing for a single commit.

## 🧭 Across all your projects (optional)

The skill works inside one project at a time. If you jump between repos, or just want a record of everything you build with AI, add the companion **`buildinpublic` CLI**. It keeps one private journal of every Claude Code, Codex and Antigravity session in every project, in `~/.buildinpublic/` (`%USERPROFILE%\.buildinpublic\` on Windows). It runs on **macOS, Windows and Linux**.

**Install**

```sh
# macOS / Linux
curl -fsSL https://raw.githubusercontent.com/chetanya1998/build-in-public/main/install-cli.sh | sh
```
```powershell
# Windows (PowerShell). Needs Git and Python 3.9+: winget install Git.Git Python.Python.3.12
cd ~
git clone https://github.com/chetanya1998/build-in-public
cd build-in-public
powershell -ExecutionPolicy Bypass -File install.ps1
# then open a new terminal, so the buildinpublic command is found
```

`-ExecutionPolicy Bypass` is needed because Windows blocks downloaded scripts by default; it applies to this one run only. Without cloning, `irm https://raw.githubusercontent.com/chetanya1998/build-in-public/main/install.ps1 | iex` works too, but still needs Git installed.

Or `uv tool install "build-in-public[full] @ git+https://github.com/chetanya1998/build-in-public"`, then `buildinpublic setup`. The CLI also installs this repo's skill into every agent it finds, so on Windows it's the easiest way to get both.

`buildinpublic setup` asks eight short questions:

1. When to capture: live, hourly or nightly
2. What time your summary should arrive
3. Notification, email or both
4. Whether to offer localhost screenshots
5. After how many days without a post to remind you
6. What to do with new projects
7. Which folders to never record
8. Which platforms you post on

Then it connects your agents and schedules the jobs.

| | What you get |
|---|---|
| **Every session, every project** | Claude Code's `SessionEnd` hook and Codex's `Stop` hook capture each session as it ends. An hourly sweep catches Antigravity. Each session gets a summary: what you asked, what got built, files, commands, time spent and a story score. |
| **New projects found for you** | A session in a folder it hasn't seen is a new project. It asks once: *content on*, *journal only* or *ignore*. Nothing is used for posts until you say so, and excluded folders (client work, say) are never read. |
| **Hooks and related reading** | For your best sessions: opening lines tailored to what you did, high-engagement post titles from your space this month, and related articles from Hacker News, dev.to, Reddit and GitHub. |
| **Screenshots, with your OK** | It notices when a localhost dev server is running or an agent opens your app in a browser, and asks before capturing framed desktop and mobile shots. It also makes code images on request. |
| **Daily summary** | Where your time went across projects, the strongest story, hooks, screenshots and drafts written by your own agent. On weak days it says why and suggests easy posts instead. |

```sh
buildinpublic                          # every command in one list: pick a number to run it (also: help, --help)
buildinpublic today                    # today across all projects
buildinpublic week --project myapp     # weekly rollup
buildinpublic search stripe webhook    # find any past session
buildinpublic projects                 # everything it has seen
buildinpublic project myapp content    # use this project for posts (journal | ignore)
buildinpublic posts --today            # today's drafts; `posts <id>` prints one, ready to copy
buildinpublic shot url http://localhost:3000
buildinpublic shot code src/billing.ts --lines 20-48 --caption "the one-line fix"
buildinpublic doctor --test            # check everything, send a test notification
```

In zsh (the default Mac shell), type `buildinpublic` or `buildinpublic help`: an unquoted `?` is a file wildcard there, so `buildinpublic help?` is stopped by the shell before it runs.

<details>
<summary><b>How it works on each OS</b></summary>

<br>

| | macOS | Windows | Linux |
|---|---|---|---|
| Schedule | launchd | Task Scheduler | systemd user timers (cron fallback) |
| Notifications | Notification Center | toast | `notify-send` |
| Screenshot permission | native dialog | message box | zenity / kdialog |
| Email | Apple Mail (no password) | Gmail app password in Credential Manager | `sendmail` (no password) |
| Sessions read from | `~/.claude`, `~/.codex`, `~/.gemini` | same under `%USERPROFILE%`, plus WSL | same |

No desktop, on an SSH box say? Reminders and screenshot offers wait, and your agent asks you in the next session instead. The email address is shared with the skill, in `~/.config/buildinpublic/email.json`.

</details>

## 🔔 Reminders when you go quiet

With the CLI installed, two days without a post (you choose the number) gets you a notification. **The next time you open Claude Code, Codex or Antigravity, your agent asks first:**

> Quick one before we start: it's been 2 days since your last post. Your draft *"The one-line fix that ended $9.999 invoices"* is ready. Post it, edit it, or skip it?

If nothing's worth posting, it asks what you're working on and turns your answer into a "what I'm building" post. If you're not coding at the moment, it offers a low-effort idea. Say *"not now"* and it snoozes. Mark posts with `buildinpublic posted latest` (or tell your agent "I posted it") and the timer resets.

## 🪟 The Build in Public app

Setup adds a **Build in Public** app: in Applications on macOS, the Start menu and desktop on Windows, and your app menu on Linux. Double-click it and your dashboard opens in its own window, and Bip says hi. Everything it shows comes from `~/.buildinpublic` and your projects' `.buildinpublic/` folders, so your progress is always there.

| Screen | What you do there |
|---|---|
| **Today** | Bip's greeting, a box to jot down what you're thinking, and what needs you: posts due now (Copy, Mark posted), drafts to review, approved posts to schedule. |
| **Posts** | Every post from every project, on a board by status (drag a card to change it) or as a list with impressions and engagement. |
| **Post** | Edit the text with a live preview for X Short (as a thread), X Long or LinkedIn, the platform's measures (length, hook, hashtags, "see more" cut), its session and images, and every earlier version, with a word diff and Restore. Copy it, post it yourself, mark it posted, then add its numbers. If your agent edits the file while you're in it, nothing is overwritten. |
| **Calendar** | The month: scheduled and posted posts, and the days you worked. Drag a scheduled post to another day. |
| **Timeline** | Your sessions, newest first. Open one for its summary, files and screenshots, and make a post from it. |
| **Media** | Every screenshot: from your agents, `buildinpublic shot`, approved captures and board snapshots. Zoom in, and attach one to a post. |
| **Ideas** | The chats, boards and notes Bip kept, and the sites it may use. |

While the app is open (or always, if you turn on **Start Bip when I log in**), Bip runs a few things in the background:
- a reminder when a scheduled post is due;
- the weekly update check;
- if you're at your computer and nothing has been kept for an hour (you choose how long), one question asking whether you want to note something down. Never during quiet hours or while you're away.

The dashboard never posts for you and never connects to your social accounts.

```sh
buildinpublic app            # open it (same as double-clicking)
buildinpublic app install    # add or refresh the app icon
```

### Updates

Once a week Bip checks GitHub for a new version. When there is one, an **Update ready** button appears in the app's top bar, with what's new. Press **Update now**: Bip installs it the same way you installed it (pip, uv or pipx), refreshes the skill and hooks, and reopens. Your posts, journal, chats and settings aren't touched. You can also check from **Settings**, or run:

```sh
buildinpublic update           # check, show what's new, and ask before installing
buildinpublic update --check   # only check
```

*Publishing an update (maintainers):* bump `version` in `pyproject.toml` and `__version__` in `src/buildinpublic/__init__.py`, push to `main`, and optionally make a GitHub release (`v0.5.0`) with notes. The release notes show up as "What's new" in the app.

## 💡 Think in Public (Beta)

A lot of building happens before any code: brainstorming a startup idea with Claude or ChatGPT, mapping it out on a whiteboard, researching a market. With Think in Public, Bip keeps the chats and boards you choose so they can become posts too.

Turn it on in the app's **Sites** tab, or with `buildinpublic ideas connect`, then load the Bip extension in Chrome, Edge or Brave.

- **Claude and ChatGPT out of the box. Other sites only if you add them:** Gemini, Perplexity, Excalidraw, tldraw, Miro, FigJam, Whimsical, draw.io, Lucid, Notion, or any address you type. The browser asks for your OK for each one.
- **It asks once per chat or board.** It waits until a reply has arrived and you've stopped typing. Temporary and incognito chats are never kept.
- **Boards:** Bip keeps the board's text (for Excalidraw, the words on the board). Press **Snap this board** in the Bip button, or <kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>B</kbd>, to keep a picture.
- **Never your passwords or keys.** Bip doesn't read form fields, what you type, or which keys you press. It steps away on sign-in, password and payment pages. Sign-in, email, banking and password-manager sites can't be added at all. Secrets that appear in a chat are redacted before anything is saved.
- **Local only.** The extension talks to the app through the browser's native messaging (no network port), and everything is stored in `~/.buildinpublic/ideas/`.

`buildinpublic ideas status | list | show <id> | forget <id> | pause | resume | off`. Next on the way: turning kept chats and boards into posts formatted for each platform, and a scheduled ideas email.

## 🚀 Getting started

### 1. Check the requirements

- **Python 3.9 or newer.** macOS already has it. Check with `python3 --version`.
- **git**, and a project that's a git repo.
- **macOS or Linux** for the skill's scripts. On **Windows**, use the [CLI](#-across-all-your-projects-optional), which needs only Python.
- **At least one agent:** [Claude Code](https://claude.com/claude-code), Codex or Antigravity.
- **Optional, for capture images:** Playwright, installed for the same `python3`:
  ```sh
  python3 -m pip install --user playwright
  python3 -m playwright install chromium
  ```
  Without it, terminal captures are saved as text only, and browser captures are skipped.

### 2. Install the skill

**Easiest: ask your agent.** Paste the prompt for your computer into Claude Code, Codex or Antigravity.

macOS or Linux:

```text
Install the Build Your Product in Public skill for me (https://github.com/chetanya1998/build-in-public). I'm on macOS or Linux. Run:

git -C ~/build-in-public pull 2>/dev/null || git clone https://github.com/chetanya1998/build-in-public ~/build-in-public
sh ~/build-in-public/install.sh

Keep the clone in my home folder, not in this project. If a step fails, show me the error and stop. When it's done, tell me where the skill was installed and remind me to restart you, so I can say "set up build in public" in my project.
```

Windows (this installs the [CLI](#-across-all-your-projects-optional), which brings the skill into every agent, because the skill's own scripts need macOS or Linux):

```text
Install Build Your Product in Public for me (https://github.com/chetanya1998/build-in-public). I'm on Windows. Run this one command; it works from PowerShell and from Git Bash:

powershell -NoProfile -ExecutionPolicy Bypass -Command 'cd ~; if (Test-Path build-in-public) { git -C build-in-public pull } else { git clone https://github.com/chetanya1998/build-in-public }; & .\build-in-public\install.ps1'

It needs Git and Python 3.9 or newer. If either is missing, stop and tell me to run: winget install Git.Git Python.Python.3.12
When it's done, tell me what it installed, and remind me to open a new terminal and restart you.
```

**Or run it yourself** on macOS or Linux. The clone lives in your home folder, not in your project:

```sh
git clone https://github.com/chetanya1998/build-in-public ~/build-in-public
sh ~/build-in-public/install.sh
```

To update later: `git -C ~/build-in-public pull`, then `sh ~/build-in-public/install.sh` again.

On **Windows**, in PowerShell (needs Git and Python 3.9+: `winget install Git.Git Python.Python.3.12`, then open a new PowerShell):

```powershell
cd ~
git clone https://github.com/chetanya1998/build-in-public
cd build-in-public
powershell -ExecutionPolicy Bypass -File install.ps1
```

When it finishes, open a new terminal and restart your agent.

This installs it for your user, in every supported agent, so it works in all your projects:

| Agent | Installed to |
|---|---|
| Claude Code | `~/.claude/skills/build-in-public` |
| Codex | `~/.agents/skills/build-in-public` |
| Antigravity | `~/.gemini/config/skills/build-in-public` |

<details>
<summary>Other ways to install</summary>

<br>

```sh
sh install.sh --only claude        # one agent only: claude, codex or antigravity
```

To install into **one project only**, run the installer **from that project's folder**:

```sh
cd ~/code/my-app                                  # your project
sh /path/to/build-in-public/install.sh --project   # where you cloned this repo
```

That puts it in `.claude/skills/` (Claude Code) and `.agents/skills/` (Codex and Antigravity) inside the project.

</details>

### 3. Restart your agent

Agents load skills when a session starts. Close your agent and open it again, or start a new session.

### 4. Set it up in your project

Open your **own project** in your agent and say:

> **set up build in public**

It reads your README and code first, then asks only what it can't work out:

| It asks | Why |
|---|---|
| What you're building, who it's for, why you, your stage | So posts tell one consistent story |
| Your platforms and voice | X, LinkedIn, Threads, Reddit, dev.to or short video |
| What's off-limits | Client names, revenue, internal URLs: these are always redacted |
| **When you want the daily gist** | For example 19:00. Scheduled with launchd (macOS) or cron (Linux) |
| **Your email address** (optional) | Only the address: no password, no mail server |
| **Add approved posts to your commits?** (optional) | So you can open them on GitHub after you push |
| Your app's local URL | For browser captures, for example `http://localhost:3000` |

Then it creates `.buildinpublic/` in your project, adds the logging and capture rule to `AGENTS.md`, `CLAUDE.md` and `GEMINI.md`, installs the git hooks you said yes to, schedules the gist, and runs a checkup.

**If you gave an email address on macOS**, send a test once from a terminal in your project. macOS will ask you to let it use Mail, and Mail needs at least one account set up:

```sh
python3 ~/.claude/skills/build-in-public/scripts/notify.py --test
```

### 5. Use it every day

You mostly just code. Here's a day:

1. **Code as usual** with your agent. After each meaningful task it adds a short entry to today's log, quietly, in one line.
2. **When something's worth showing**, it asks: *"Capture this for today's story? 1) terminal output 2) browser screenshot 3) skip"*. Say yes or no. Nothing is captured without a yes.
3. **At your gist time**, you get a notification (and the email, if you set one) with what you shipped and **5 to 7 suggested posts**.
4. **Pick one.** Open your agent in the project and say **"review my posts"** or **"write post 2 for LinkedIn"**. It drafts the post with the real anecdote, the trend it rides and the image to attach.
5. **Revise it** until you like it ("shorter", "less formal", "lead with the number"), then approve it.
6. **Commit and push as usual.** If sharing is on, the approved post and its image go along with your commit. Open `.buildinpublic/posts/README.md` on GitHub, on any device.
7. **Post it yourself**, then tell your agent **"I posted it"** with the link, so later posts can call back to it.

> **How the nightly brief signs in.** It runs your own `claude` (or `codex`), signed in through that tool's own sign-in, on your own subscription. Build in Public never collects or stores your Claude, ChatGPT or Google credentials: Anthropic's terms keep subscription sign-in inside its own apps. In the app, **Settings → Your AI** shows which agents you have, opens their own sign-in, and tests them.
>
> If the agent's sign-in has expired at gist time, the gist still arrives, written without it, and tells you to open `claude` once. For nightly runs that never depend on a sign-in, save your own Anthropic API key (billed per use) in your system's secret store:
>
> ```sh
> python3 ~/.claude/skills/build-in-public/scripts/agent_auth.py set   # paste it here, not in a chat
> python3 ~/.claude/skills/build-in-public/scripts/agent_auth.py test
> ```
>
> With the CLI, including on Windows: `buildinpublic agent-auth set`. A Claude token saved by an earlier version is deleted on the next run.

> **No headless agent for the scheduled run?** The gist still arrives, built from what was found that day. Say **"build in public brief"** to your agent to get the story and the suggested posts. For the full brief at your gist time, set `"agent": "claude"` (needs the `claude` CLI) or `"agent": "codex"` in `.buildinpublic/config.json`.

### 💬 Things to say to your agent

| Say | What happens |
|---|---|
| "set up build in public" | One-time setup in this project |
| "log this" | Adds today's log entry now (your agent also does this after tasks) |
| "capture this" | Offers a terminal or browser capture, and asks first |
| "build in public brief" | Writes today's brief and the list of suggested posts now |
| "my posts" / "today's posts" | Every saved post with its status, or today's suggestions and posts |
| "show post 2" | One post as clean text, hook first, ready to copy |
| "review my posts" | Shows the suggested posts so you can pick one |
| "write post 2 for LinkedIn" | Drafts it; you revise and approve it |
| "I posted it" | Marks it posted, with the link, and adds it to your story so far |
| "weekly recap" | Offers recap angles from the week's briefs |
| "build in public help" (or just "help?") | Lists everything you can say and run, numbered; pick one and it does it. "help?" alone works in projects you've set up. |
| "what did I do this week?" | With the CLI: your sessions across all projects, with time spent |
| "not now" (to a reminder) | Snoozes the reminder for a day |

### 🔄 Update or remove it

**Update** to the latest version:

```sh
cd build-in-public && git pull && sh install.sh
```

**Remove it from a project:** from the project's folder, stop its daily schedule:

```sh
sh ~/.claude/skills/build-in-public/scripts/schedule.sh --remove
```

Then delete the Build Your Product in Public lines from `.git/hooks/post-commit` and `.git/hooks/pre-commit`, and the Build Your Product in Public section from `AGENTS.md`, `CLAUDE.md` and `GEMINI.md`. Your `.buildinpublic/` folder is yours to keep or delete.

**The CLI:** `buildinpublic uninstall` removes its hooks, skill copies and schedule. Your journal in `~/.buildinpublic/` stays until you delete it.

**Uninstall it everywhere:** first remove it from each project as above, then delete the `build-in-public` folders from the table in step 2, and `~/.config/buildinpublic/`.

<details>
<summary><b>Run the scripts by hand</b></summary>

<br>

```sh
SKILL=~/.claude/skills/build-in-public
python3 $SKILL/scripts/menu.py                                # every script in one list: pick one to run it
python3 $SKILL/scripts/capture.py terminal --cmd "npm test"   # asks y/N, then captures
python3 $SKILL/scripts/capture.py browser --url http://localhost:3000 --mobile
python3 $SKILL/scripts/capture.py candidates                  # agent screenshots awaiting a yes or no
python3 $SKILL/scripts/capture.py approve <id>                # or: reject <id>
python3 $SKILL/scripts/collect.py --inspect                   # which sessions were found for this repo?
sh $SKILL/scripts/nightly.sh                                  # the full daily run, now
python3 $SKILL/scripts/notify.py --test                       # send a test email (if you set one)
python3 $SKILL/scripts/share.py                               # rebuild posts/README.md now
python3 $SKILL/scripts/posts.py --today                       # today's posts; show 2 prints one, ready to copy
python3 $SKILL/scripts/brief_check.py                         # check today's brief: sections, fields, links
sh $SKILL/scripts/schedule.sh --time 19:00                    # change the gist time (--remove to stop)
python3 $SKILL/scripts/doctor.py                              # check the setup
```

</details>

<details>
<summary><b>Where the data comes from</b></summary>

<br>

| Source | Read from | Notes |
|---|---|---|
| Claude Code | `~/.claude/projects/<repo-path>/*.jsonl` | prompts, agent replies, edited files, commands |
| Codex | `~/.codex/sessions/YYYY/MM/DD/*.jsonl[.zst]` | only sessions whose `cwd` is this repo; `.zst` needs `zstd` |
| Antigravity | `~/.gemini/antigravity*/brain/*/` | task, plan and walkthrough artifacts; its screenshots become candidates |
| git | `git log`, `git diff --stat` | plus `commits.log` from the optional hook |
| Captures | `.buildinpublic/daily/<date>/captures/` | only what you approved |
| Trends | Hacker News, Reddit, GitHub, dev.to (no API keys) + your agent's web search | built from today's work, your topics and your stack |

Agent session formats change between releases, so the parser is deliberately tolerant. If a source shows 0 sessions, run `doctor.py` or `collect.py --inspect` and open an issue.

</details>

<details>
<summary><b>What gets created in your project</b></summary>

<br>

```
.buildinpublic/
├── narrative.md        product, audience, voice, off-limits, story so far
├── config.json         topics, platforms, gist time, agent, app URL, capture, notify, email
├── log/                entries your agents write during the day
├── commits.log         from the optional git hook
├── daily/2026-10-22/
│   ├── digest.md       sessions + git + log + captures, redacted
│   ├── trends.md       discussions near today's work, your project and your stack
│   ├── captures/       approved terminal and browser captures + captures.json
│   ├── brief.md        the gist and the suggested posts
│   └── nightly.log
├── posts/              drafts you chose: suggested → approved → posted
│   ├── README.md       approved posts with images, for GitHub
│   └── images/
└── assets/             anything else you saved for posts
```

Your email address lives outside the repo, in `~/.config/buildinpublic/email.json` (`{"to": "you@example.com"}`), and is shared by all your projects.

</details>

## 🩺 Troubleshooting

```sh
python3 ~/.claude/skills/build-in-public/scripts/doctor.py
```

It checks your tools (Python, git, zstd, Playwright, your agent's CLI), the `.buildinpublic/` setup, the logging rules, the git hook, gist delivery (notification and how the email would be sent), sharing posts with commits, the schedule, which sessions it can find for the last 7 days, and errors from the last run. It's read-only and makes no network calls. Paste its output into an [issue](https://github.com/chetanya1998/build-in-public/issues) if you're stuck.

### Points of failure

The gist is a pipeline (schedule → collect → trends → your agent writes the brief → link check → notification and email), and a later step can look fine after an earlier one failed. **The files in `.buildinpublic/daily/<date>/` tell you where a run stopped**, and the end of that day's `nightly.log` tells you why:

| What you see | Where it stopped | Most common cause | Fix |
|---|---|---|---|
| No folder for that day | Schedule | The computer was off at gist time | `sh <skill>/scripts/nightly.sh "$PWD" <date>` reruns it |
| The gist arrives hours after your gist time | Schedule | The Mac was asleep: the job started during a short background wake and froze when it slept again. It now holds the Mac awake while it runs, but can't wake it. | Wake it daily just before: `sudo pmset repeat wakeorpoweron MTWRFSU 18:55:00` (5 minutes before yours; `doctor.py` prints it) |
| The email says "Written without your agent" | The agent writing the brief | `OAuth session expired`: the terminal `claude` sign-in expired. Signing in to the desktop app doesn't renew it. | Open `claude`, then `/login` (or **Settings → Your AI → Sign in** in the app). For runs that never need a sign-in: your own API key, `agent_auth.py set` |
| `brief.md`, no email, log says `via mail-app` | Apple Mail | Mail accepted it but didn't send it: stuck in the Outbox | Check Mail's Outbox and account, or switch to Gmail SMTP |
| `brief.md`, no email, log ends in `SMTPServerDisconnected` | Gmail login | The saved password isn't a 16-letter app password | Create an [app password](https://myaccount.google.com/apppasswords) and save it with `security add-generic-password -U …` |
| The log is always empty | Logging | Claude Code reads `CLAUDE.md`, not `AGENTS.md` | Put the rule, or `@AGENTS.md`, in `CLAUDE.md` |
| `Claude Code: 0 session(s)` | Collect | The agent was started in a different folder | Start it inside the project |

Resend one day's gist with `python3 <skill>/scripts/notify.py --date <date>`. Test email on its own with `notify.py --test --no-desktop`.

The full list, with every message and its fix, is in **[TROUBLESHOOTING.md](skills/build-in-public/TROUBLESHOOTING.md)**. It's installed with the skill, so you can also just ask your agent *"why didn't I get my gist?"*.

## 🔒 Privacy

| | |
|---|---|
| 🏠 **Runs locally** | Session files are read on your machine and never uploaded by these scripts. Network calls: the trend searches (keywords only) and the optional gist email, sent to you from your own mail app. |
| ✋ **Captures need a yes** | Nothing from your terminal or browser is saved without your approval, and agent screenshots stay candidates until you approve them. |
| 🧹 **Secrets redacted** | API keys, tokens, JWTs, private keys and emails are removed from digests and captures, plus every term you list under **Off-limits**. |
| 🔑 **No passwords** | Email needs only your address. It's sent through the mail app you're already signed in to. |
| 🐙 **You choose what's shared** | Only posts you approved go into commits, and only if you turned sharing on. |
| 📁 **This repo only** | The skill skips sessions from other projects. The optional CLI journals all of them, but new projects stay journal-only until you turn content on, and excluded folders are never read. |
| 🤖 **Your agent, your model** | When your agent writes the brief, the redacted digest goes to that agent's model, like any other prompt. |
| 💡 **Only where you said yes** | Think in Public (Beta) runs on claude.ai, chatgpt.com and the sites you added, and keeps only the chats and boards you agreed to. It never reads form fields, passwords or keystrokes, and never sees other sites, apps or your desktop. |
| 🚫 **Never posts** | It drafts. You post. |

## 🚧 Roadmap

- [x] **Easy to trust.** `doctor.py`, tests on sample sessions for every agent, CI on macOS and Linux.
- [x] **Your day, your approval.** Captures only with your OK, trends from your stack and today's work, the scheduled gist by notification and optional email, choosing what to post, and approved posts on GitHub with your commits.
- [x] **Every project, every OS.** The `buildinpublic` CLI: a journal across all projects, live hooks, reminders that ask inside your agent, and Windows support.
- [ ] **Learns what works.** Log how each post did, so suggestions are ranked by what gets a response from *your* audience. Voice training from your best past posts.
- [ ] **Better visuals.** Before/after pairs, metric cards, GIFs from browser-test recordings.
- [ ] **More reach.** Cursor, Windsurf, Gemini CLI and Aider. Export to Typefully or Buffer (you still approve every post).

## 🤝 Contributing

PRs are welcome, especially new agents (Cursor, Windsurf, Gemini CLI), new trend sources and better prompts. Tests use only the standard library, and CI runs them on macOS and Linux, plus the CLI's tests on Windows:

```sh
python3 -m unittest discover tests
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for how to add a session source.

## 📄 License

[MIT](LICENSE) © Chetanya
