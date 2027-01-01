# Srboli commands

From the source folder put `.venv/bin/python3` in front; a downloaded build
is its own program, so `main.py` becomes the program's name.
This file is generated: `python3 -m core.cli_docs`.

## Starting Srboli

- Open the app: `main.py`
- Open one tool: `main.py --open drawing`
- Open files: `main.py song.mp3`
- Test the tools (report file optional): `main.py --functest report.txt`
- Check that every screen loads: `main.py --selftest`

## Command line (`main.py --cli ...`)

Add `--json` for output a program can read. Commands marked *writes* create new
files and never replace one.

### Tools

**`version`**  
Print the Srboli version.

**`inspect PATH`**  
What a file really is, its size, dates and permissions.

**`hash PATH`**  
Checksums of a file (md5, sha1, sha256, sha512).

- `--algo`: one algorithm instead of all

**`qr TEXT --out OUT`** *writes*  
Make a QR code picture from text.

- `--level`: error correction
- `--force`: replace the file if it exists

**`convert PATH --to TO`** *writes*  
Convert a file to another format (a new file; the original is untouched).

- `--out-dir`: folder for the result (default: next to the file)
- `--dry-run`: only say what would happen

**`color VALUE`**  
Show one colour as HEX, RGB and HSL.

**`disk PATH`**  
Where the space went in a folder (read-only).

**`calc EXPRESSION`**  
Work out an arithmetic expression (safe: numbers and + - * / ** % only).

**`json PATH`**  
Check, pretty-print or minify a JSON file (read-only; prints the result).

- `--mode`: what to do
- `--repair`: first fix the usual chatbot slips (code fences, curly quotes, trailing commas)

**`regex PATTERN`**  
Find regular-expression matches in a file or in text.

- `--file`: file to search
- `--text`: text to search (instead of --file)
- `--flags`: i = ignore case, m = multiline, s = dot matches newline

**`text-stats PATH`**  
Counts for a text file: characters, words, lines and the most used words.

**`diff A B`**  
Compare two text files line by line.

- `--ignore-space`: ignore spaces
- `--ignore-case`: ignore upper/lower case

**`cleanup-scan`**  
List the junk Srboli's Cleanup could remove and how big it is (read-only: this never deletes).

**`split PATH --out-dir OUT-DIR`** *writes*  
Split a file or folder into volumes no bigger than a limit (for upload and attachment limits); join puts them back. Originals are never changed.

- `--max-mb`: most MB per volume (1 MB = 1,000,000 bytes); default 25
- `--count`: a number of volumes instead of a size (files stay whole)
- `--max-files`: most files in one volume
- `--packing`: folders, or zips
- `--name`: start of the volume names
- `--exclude`: names to leave out, e.g. "*.tmp, Thumbs.db"
- `--keep-whole`: never cut a file into parts
- `--dry-run`: only show the plan

**`join PATH`** *writes*  
Put the volumes made by split back into the original files, and check them.

- `--out-dir`: folder that gets the rebuilt files (default: the volume folder)

**`upscale PATH --out-dir OUT-DIR`** *writes*  
Make a picture 4x (or 2x) bigger with AI. A new file; needs the upscaler installed from Image Tools first.

- `--kind`: what the picture is
- `--factor`: how many times bigger

### Setup

**`list`**  
List the commands.

**`mcp-status`**  
Show what an AI may do through Srboli's MCP server.

**`mcp-enable`**  
Switch the MCP server on (it starts with no commands allowed).

**`mcp-disable`**  
Switch the MCP server off.

**`mcp-allow NAME`**  
Allow the AI to use a command (or all-readonly).

**`mcp-deny NAME`**  
Stop the AI from using a command (or all).

**`mcp-allow-folder PATH`**  
Let the AI's file arguments point inside this folder.

**`mcp-deny-folder PATH`**  
Remove an allowed folder (or all).

**`mcp-writes MODE`**  
Allow or refuse commands that create files (qr, convert).

## AI apps (MCP)

MCP lets an AI app (Claude Desktop, Claude Code and others) use the commands below.
You only need it if you want an AI to work with your files. It is off until you
switch it on (in the app: Settings, AI apps (MCP)), and the AI can never change
these settings. The same from a terminal:

    main.py --cli mcp-enable
    main.py --cli mcp-allow all-readonly      (or one command name)
    main.py --cli mcp-allow split             (commands that create files: by name)
    main.py --cli mcp-writes on               (needed for those)
    main.py --cli mcp-allow-folder ~/Documents
    main.py --cli mcp-status

The app's AI apps (MCP) page shows what to put in the AI app, ready to copy:
the program that starts Srboli, then --mcp.
