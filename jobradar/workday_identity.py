"""Canonical identity of a public Workday listing, independent of transport."""
import re
from urllib.parse import unquote

def canonical_path(raw):
    if not isinstance(raw,str) or not raw.startswith('/job/') or len(raw)>8192:
        return None
    if re.search(r'%(?![A-Fa-f0-9]{2})',raw):
        return None
    try:
        path=unquote(raw,errors='strict')
    except UnicodeError:
        return None
    if (any(c in path for c in ('?', '#', chr(92))) or any(ord(c)<32 or ord(c)==127 for c in path)
        or re.search(r'%[0-9a-fA-F]{2}',path)
        or any(p.strip() in ('','.','..') for p in path.split('/')[1:])):
        return None
    return path

def validate_board(board):
    if not isinstance(board,dict):return False
    jobs=board.get('jobs')
    if (not isinstance(jobs,list) or type(board.get('total')) is not int or
        not 0<=len(jobs)==board['total']<=5000 or board.get('complete',True) is not True
        or board.get('next_cursor') is not None or board.get('unidentified') or board.get('new_unreadable')
        or board.get('skipped_malformed',0) and board.get('carried',0)!=board['skipped_malformed']):
        return False
    seen=set()
    for row in jobs:
        if not isinstance(row,dict) or not isinstance(row.get('title'),str) or not row['title'].strip():return False
        key=canonical_path(row.get('externalPath'))
        if not key or key in seen:return False
        seen.add(key)
    return True
