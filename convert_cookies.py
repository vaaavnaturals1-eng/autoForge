import http.cookiejar as cookielib
import json
from io import StringIO
import sys

def netscape_to_playwright(netscape_path, output_path):
    cookie_jar = cookielib.MozillaCookieJar()
    cookie_jar.load(netscape_path, ignore_expires=True, ignore_discard=True)
    cookies = []
    for c in cookie_jar:
        val = c.value
        # Strip surrounding double quotes if present
        if val.startswith('"') and val.endswith('"') and len(val) >= 2:
            val = val[1:-1]
        # Known auth cookies that should be httpOnly
        auth_cookies = {'li_at', 'li_rm', 'JSESSIONID', 'bscookie', 'lidc'}
        http_only = c.has_nonstandard_attr('HttpOnly') or c.name in auth_cookies
        cookie_dict = {
            'name': c.name,
            'value': val,
            'domain': c.domain,
            'path': c.path,
            'expires': c.expires if c.expires else -1,
            'httpOnly': http_only,
            'secure': c.secure,
            'sameSite': 'Lax'  # default
        }
        cookies.append(cookie_dict)
    state = {
        'cookies': cookies,
        'origins': [
            {
                'origin': 'https://www.linkedin.com',
                'localStorage': [],
                'sessionStorage': []
            }
        ]
    }
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(state, f, indent=2)
    print(f'Converted {netscape_path} to {output_path}')

if __name__ == '__main__':
    if len(sys.argv) != 3:
        print('Usage: python convert_cookies.py <netscape_file> <output_json>')
        sys.exit(1)
    netscape_to_playwright(sys.argv[1], sys.argv[2])