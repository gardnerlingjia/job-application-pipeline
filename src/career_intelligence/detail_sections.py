"""Line-boundary sections for newly captured details; retain original evidence text."""
import re

from src.career_intelligence.role_text import plain_text

HEADINGS = {
    'duties': r'was tragen sie bei|how you.ll make an impact|(?:deine|ihre|meine|your)?\s*(?:aufgaben|responsibilities|tasks)|'
              r'(?:deine|ihre|your|die) (?:rolle|role)|what you.ll do|key job responsibilities|'
              r'was zu tun ist|gestalte mit uns.*|verändere (?:mit uns.*|die welt.*)|'
              r'diese aufgabenvielfalt bieten wir|diese aufgaben erwarten dich|deine weiteren aufgaben sind unter anderem|deine zukünftigen aufgaben|dein impact|deine mission|ihr aufgabengebiet|'
              r'das erwartet dich|darum geht.s|wo du mit anpacken kannst|'
              r'was (?:ihre aufgaben sein werden|du bei uns machst.*)|'
              r'verantwortlichkeiten und aufgaben|stellenbeschreibung|'
              r'what (?:you.ll do|we.d love you to do.*)|what do you contribute',
    'required': r'was bringen sie mit|wir freuen uns über|fachliche qualifikationen|sprachliche . interkulturelle qualifikationen|persönliche kompetenzen|profil|ihre qualifikationen|your success is grounded in|für die rolle bringst du folgenden hintergrund mit \(muss.anforderungen\)|(?:dein|ihr|your) profil[e]?|(?:basic|minimum|required) qualifications|'
                r'qualifikationen|requirements|das bringst du mit|was du mitbringst|'
                r'your skills|what you bring|deine kompetenzen|dein kompetenzprofil|'
                r'deine qualifikationen|ihr kompetenzprofil|meine kompetenzen|'
                r'was mitzubringen ist|so überzeugst du uns|das bringen sie mit|'
                r'what you.ll bring|(?:dein|deine) skills?|dein skillset|'
                r'(?:ihre|deine) fähigkeiten und erfahrungen|was du mitbringen solltest|'
                r'was wir (?:von ihnen erwarten|uns wünschen)|wir (?:suchen jemanden|wünschen uns jemanden) mit|'
                r'we.d love to meet you if|qualifications|what do you bring along|'
                r'was du mitbringst must.have|was wir mitbringen',
    'preferred': r'plus,? aber kein muss|.*\(kann.anforderungen\)|preferred qualifications|nice.to.have|außerdem von vorteil|wünschenswert|'
                 r'kein muss,? aber von vorteil|von vorteil|nice.to.have.kenntnisse',
    'employer': r'über uns|about us|about the company|about the team|über \w+',
    'other': r'was bieten wir ihnen|sie haben fragen|wie treten sie mit uns in kontakt|ihre vorteile|you are much more than your qualifications.*|warum wir|dein mindset|das spricht für deine karriere bei uns|bleiben da noch fragen offen\??|(?:das|wir) bieten(?: (?:wir )?(?:dir|ihnen))?|was wir dir bieten|(?:deine|ihre) benefits|benefits|'
             r'what we offer|das erwartet (?:dich|sie) bei uns.*|hinweis zur gleichbehandlung|'
             r'additional information|weitere informationen|flexikompass.*|das bietet dieser job|'
             r'das besondere an dieser stelle|du bist viel mehr als deine qualifikationen.*|'
             r'(?:unser|unsere) (?:angebot|benefits)|deine (?:benefits|chance|zukunft.*)|'
             r'was (?:wir dir bieten|wir ihnen bieten)|our offer|inclusive by design',
}


def captured_sections(description):
    result = {key: [] for key in [*HEADINGS, 'unstructured']}
    current = 'unstructured'
    text = plain_text(description).replace('’', "'").replace('\u00a0', ' ')
    text = re.sub(r'(?<=[a-z.!])-(?= [A-Z])', '\n', text)
    # Explicit section labels may occur in provider-wrapped running text. Only
    # complete known labels with colon delimiters are lifted out of paragraphs.
    inline = r'Diese Aufgaben erwarten Dich|Wir suchen jemanden mit|Deine weiteren Aufgaben sind unter anderem|Plus,? aber kein Muss|Das spricht für Deine Karriere bei uns'
    text = re.sub(r'(' + inline + r')\s*:\s*', r'\n\1:\n', text, flags=re.I)
    text = re.sub(r'(Dein Profil|Verantwortlichkeiten und Aufgaben)(?=[A-ZÄÖÜ])', r'\n\1\n', text)
    # Detect hard-wrapped provider paragraphs, not ordinary bullet lists. A run
    # of four short lines is paragraph wrapping; blank lines/labels stay intact.
    blocks = text.split('\n')
    joined, run = [], []
    def flush():
        joined.extend([' '.join(run)] if len(run) >= 4 else run)
        run.clear()
    for line in blocks:
        if line.strip() and len(line) < 90 and not line.rstrip().endswith(':') and not re.match(r'^\s*[-•*]', line) and not any(re.fullmatch(p, line.strip().rstrip(':?'), re.I) for p in HEADINGS.values()):
            run.append(line)
        else:
            flush()
            joined.append(line)
    flush()
    text = '\n'.join(joined)
    for line in text.splitlines():
        heading = re.sub(r'^[\s*#•-]+|[\s:*?]+$', '', line)
        # A heading may introduce its first bullet on the same line. Only a
        # colon-delimited, full heading prefix is accepted, never an inline word.
        prefix, separator, remainder = heading.partition(':')
        found = next((k for k, pattern in HEADINGS.items()
                      if re.fullmatch(pattern, heading, re.I)), None)
        if not found and separator:
            found = next((k for k, pattern in HEADINGS.items()
                          if re.fullmatch(pattern, prefix, re.I)), None)
        if re.match(r'Wir bei \w+|Die \w+ GmbH besteht seit|.+ is an Equal Opportunity|.+ is also committed to|Privacy is a top priority|Die [\w-]+.Gruppe$', line):
            found = 'employer'
        if found:
            current = found
            if separator and remainder.strip():
                result[current].append(remainder.strip())
        elif line.strip():
            result[current].append(line.strip())
    result = {key: '\n'.join(lines) for key, lines in result.items()}
    result['role'] = '\n'.join(result[k] for k in ('duties', 'required', 'preferred', 'unstructured'))
    return result
