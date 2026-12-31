# HelpDesk Ticket System

A small IT helpdesk and asset-ticket system built with Python, Flask and SQLite. It is designed to run on Android in Termux as well as on a computer.

## Features
- Login with admin, technician and requester roles
- Create tickets for desktop, laptop, printer, network, software, account and facility issues
- Priority-based SLA due times: Critical 4h, High 8h, Medium 24h, Low 72h
- Dashboard counts, overdue tickets, search and status filter
- Ticket comments, assignment and status workflow
- Asset register (tag, name, location, assigned user)
- Staff JSON API: `/api/tickets` and `/api/stats`
- Automated tests

## Run in Termux
```bash
cd ~/projects/helpdesk-ticket-system
python app.py
```
Open `http://127.0.0.1:5002`

Demo users: `admin/admin123`, `tech/tech123`, `user/user123`. Change these before real use.

## Tests
```bash
python -m pytest -q
```
