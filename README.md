# Campusfolio

Campusfolio is a standalone college records portal for one computer. Python serves the web interface and stores accounts, attendance and marks in a local SQLite database. The first launch creates four sample courses and three fictional students. The application runs offline once its Python dependencies are installed.

## Run on an Android phone

Install [Termux from F-Droid](https://f-droid.org/en/packages/com.termux/) and open it. On your first run, enter the following commands.

```bash
pkg install -y git
git clone https://github.com/joyboy-09/college-web-app.git
cd college-web-app
bash run-android.sh
```

The launcher installs the Python runtime and packages on first use. Once the server starts, open **http://127.0.0.1:8000** in Chrome on the same phone. Sign in using the `admin` password printed in Termux. Keep Termux running while using the portal. To restart the portal later, run `cd ~/college-web-app && bash run-android.sh` in Termux. To reset your administrator password, use `bash run-android.sh reset-password admin`. Your records stay in Termux's private `~/.local/share/campusfolio` directory. Clearing Termux's app data removes the local database.

## Run on Windows

Install Python 3.12. Extract the ZIP. In the extracted folder containing `app.py`, open Command Prompt and run these commands.

```bat
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

Open **http://127.0.0.1:8000** in your browser on the same computer. Keep the command window open. On first launch it prints randomly generated passwords for the administrator account `admin` and student accounts `STU001`, `STU002` and `STU003`. Copy the password for the account you want to try. Passwords are case-sensitive.

On later runs, use only the last command. Press Ctrl+C in the server window to stop.

## Try both roles

1. Sign in as `admin`. The overview shows the number of students, combined attendance and the course count.
2. Select **Add student**, enter a name, roll number and initial password, then select **Create student**.
3. On the student's **Attendance** tab, choose a course, class date and status. Select **Save attendance**.
4. Open **Marks**, choose a course and enter an assessment name, points earned and maximum points. Select **Save marks**.
5. Sign out and sign in with the new roll number and password. The student can see their course summary, class register and assessment results.
6. To correct an entry, sign back in as the administrator, open the student's record and select **Edit** beside the entry. Update the status or score and save.

## Record rules

- All students share the four courses in this edition.
- Attendance counts one class per student, course and date. Saving the same combination updates that class. Unrecorded dates do not count as absences.
- A mark belongs to a student, course and assessment name. Saving the same combination updates the points. Changing the course, date or assessment key saves under that new key.
- Attendance percentage is 100 × present classes / recorded classes. Overall marks are 100 × total points earned / total possible points. The interface shows a dash when there are no records.

## Account recovery and storage

From the project directory, run the following command to set a new local password. Substitute a student's roll number to reset that account. The command prompts for the password privately and signs that account out of existing sessions.

```bat
.venv\Scripts\python.exe app.py reset-password admin
```

Records persist across restarts in `instance/portal.sqlite3`. To back up the portal, stop the server and copy this file. Anyone with access to this computer's project files can manage the database. The included launcher listens on the loopback address for local use.

## Project files

| File | Purpose |
| --- | --- |
| app.py | Local web server, login, session cookies, role checks and record endpoints |
| db.py | Database schema, sample data and password handling |
| static/index.html | Page structure |
| static/portal.js | Login, dashboards, record forms and navigation |
| static/portal.css | Layout, colours and mobile styling |
| requirements.txt | Python packages |

For macOS or Linux, run `python3 -m venv .venv`, then `.venv/bin/python -m pip install -r requirements.txt` and `.venv/bin/python app.py`. Use the same local browser address.
