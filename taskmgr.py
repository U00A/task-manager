import psutil
import platform
from tabulate import tabulate


def get_session_name(pid):
	"""Return the session/username for a process on Windows, or 'N/A' otherwise.

	This uses pywin32 when available. If pywin32 is not installed or an error
	occurs, returns 'N/A'.
	"""
	if platform.system() != "Windows":
		return "N/A"

	try:
		import win32process
		import win32ts

		# Use getattr so static analyzers that don't have pywin32 stubs don't
		# complain about unknown attributes. If the functions aren't present,
		# fall back to returning 'N/A'.
		proc_to_sess = getattr(win32process, 'ProcessIdToSessionId', None)
		query_info = getattr(win32ts, 'QuerySessionInformation', None)
		wts_username = getattr(win32ts, 'WTSUserName', None)

		if not proc_to_sess or not query_info or wts_username is None:
			return "N/A"

		session_id = proc_to_sess(pid)
		session = query_info(None, session_id, wts_username)
		return session or "N/A"
	except Exception:
		return "N/A"


def main():
	import argparse
	import sys

	parser = argparse.ArgumentParser(description="List processes with memory usage.")
	parser.add_argument('--sort', choices=['memory', 'pid', 'name'], default='memory',
						help='Field to sort by (default: memory)')
	parser.add_argument('--reverse', action='store_true',
						help='Reverse sort order (default: ascending)')
	parser.add_argument('--order', choices=['asc', 'desc'], default=None,
						help="Explicit sort order: 'asc' or 'desc'. If omitted, the script may prompt when run interactively.")
	parser.add_argument('--no-prompt', action='store_true',
						help='Do not prompt interactively; use defaults or provided flags')
	parser.add_argument('--top', type=int, default=0,
						help='Show only top N entries after sorting (0 = all)')
	args = parser.parse_args()

	# Build a list of dicts so we can sort easily by numeric values
	processes = []
	for proc in psutil.process_iter(['pid', 'name', 'memory_info', 'status']):
		try:
			pid = proc.info.get('pid')
			name = proc.info.get('name') or '<unknown>'
			mem_info = proc.info.get('memory_info')
			mem_mb = (mem_info.rss / (1024 * 1024)) if mem_info else 0.0
			status = proc.info.get('status') or ''
			session = get_session_name(pid) if pid is not None else 'N/A'

			processes.append({
				'name': name,
				'pid': pid,
				'session': session,
				'mem_mb': mem_mb,
				'state': status,
			})
		except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
			continue

	# Decide sort order (reverse flag) using precedence:
	# 1) explicit --reverse
	# 2) explicit --order
	# 3) interactive prompt (unless --no-prompt)
	# 4) default ascending
	if args.reverse:
		reverse_flag = True
	elif args.order is not None:
		reverse_flag = (args.order == 'desc')
	else:
		# Interactive prompt if input is a TTY and prompting isn't disabled
		if not args.no_prompt and sys.stdin.isatty():
			try:
				resp = input("Show processes in ascending or descending order? [(a)sc/(d)esc] (default asc): ").strip().lower()
			except EOFError:
				resp = ''

			if resp.startswith('d'):
				reverse_flag = True
			else:
				reverse_flag = False
		else:
			reverse_flag = False

	# Decide sort key
	if args.sort == 'memory':
		keyfunc = lambda p: p['mem_mb']
	elif args.sort == 'pid':
		keyfunc = lambda p: (p['pid'] if p['pid'] is not None else -1)
	else:  # name
		keyfunc = lambda p: (p['name'] or '').lower()

	processes.sort(key=keyfunc, reverse=reverse_flag)

	if args.top and args.top > 0:
		processes = processes[:args.top]

	table = []
	for p in processes:
		table.append([p['name'], p['pid'], p['session'], f"{p['mem_mb']:.2f} MB", p['state']])

	headers = ["Process Name", "PID", "Session Name", "Memory Usage", "State"]
	if table:
		print(tabulate(table, headers=headers, tablefmt="grid"))
	else:
		print("No processes found or insufficient permissions to list processes.")


if __name__ == '__main__':
	main()