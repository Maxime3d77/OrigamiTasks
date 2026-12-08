"""Safe Matrix formatting: CommonMark without raw HTML or remote images."""
from html.parser import HTMLParser
from markdown_it import MarkdownIt


class MessageFormatError(ValueError):
    pass


class _PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == 'br':
            self.parts.append('\n')
        elif tag == 'li':
            self.parts.append('• ')
        elif tag == 'a':
            self.links.append(dict(attrs).get('href', ''))

    def handle_endtag(self, tag):
        if tag in ('p', 'li', 'blockquote', 'pre', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
            self.parts.append('\n')
        elif tag == 'a' and self.links:
            href = self.links.pop()
            if href:
                self.parts.append(' (' + href + ')')

    def handle_data(self, data):
        self.parts.append(data)


def message_content(message, message_format='plain'):
    if not isinstance(message, str) or not message.strip() or len(message) > 15000:
        raise MessageFormatError('Message Matrix vide ou trop long (15 000 caractères maximum)')
    if message_format in ('', None, 'plain'):
        return {'msgtype': 'm.text', 'body': message}
    if message_format != 'markdown':
        raise MessageFormatError('Format de message Matrix inconnu')
    parser = MarkdownIt('commonmark', {'html': False, 'breaks': True, 'linkify': False})
    parser.enable('strikethrough').disable('image')
    rendered = parser.render(message)
    plain = _PlainText()
    plain.feed(rendered)
    plain.close()
    body = ''.join(plain.parts).strip() or message
    if len(rendered.encode('utf-8')) + len(body.encode('utf-8')) > 58000:
        raise MessageFormatError('Message enrichi trop volumineux pour Matrix')
    return {'msgtype': 'm.text', 'body': body,
            'format': 'org.matrix.custom.html', 'formatted_body': rendered}
