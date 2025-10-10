#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# vim: set tabstop=4 shiftwidth=4 expandtab:
"""
Tidy a raw OCR file for transcription.

"""

import sys
import re
from pathlib import Path
from docutils.core import publish_doctree
import jinja2
from pprint import pprint
import os
import json
import collections
import string

# =====================
# CONFIGURATION
# =====================
source_file = "raw/the-blackmailers.rst"
target_file = "raw/the-blackmailers_output.rst"
dictionary_file = "words_dictionary.json"
extra_words_file = "words_extra.json"

def load_dictionaries():
	with open(dictionary_file) as f:
		legit_words = json.load(f)
	with open("words_extra.json") as f:
		extra_words = json.load(f)
	legit_words = dict(legit_words, **extra_words)
	return legit_words
USUAL_WORDS = load_dictionaries()

# =====================
# REGEX PATTERNS
# =====================

NL_X3 = r"""\n\n\n"""
WORDS = r"""\b[\w‘'’]+\b"""
APOSTROPHES = r"[a-zA-z]+['‘’][a-zA-z]+"
NEW_PARAGRAPH = "\n\n" 
CONTRACTIONS = ["n't", "'ll", "'re", "'s"]
BRACK = r"[\[\]\{\}]" # any bracket or brace

ALL_CAPS = r"([A-Z'‘’]+[^\w])"


# OCR misreads of capital-"I"
I = [
	(r"""\s\|\n""", """ I\n"""), # vert bar at end of line
	(r"(\s\| )", " I "), # solo vert bar
	(f"(?<!{BRACK}){BRACK}(?!{BRACK})", ' I '), # bracket or brace, next to bracket or brace
	(r'([" ])1 ', r'\1I '), # numeric one after quote or space
	(r'T([ \n])', r'I\1'), # capital T alone or at EOL
]

# Space errors around punctuation
P = [
	(r"\s([?!,;:])", r"\1"), # extra space before punctuation
	(r'\.\s"\s', '." '), # extra space after quote after period
	(r',\s"\s', '," '), # extra space before closing quote after comma
	(r'[?]\s"', '?"'), # extra space between ? and quote
	(r'[!]\s"', '!"'), # extra space between ! and quote
	(r'\s"\.', '".'),   # space before quote+period (always wrong)
	(r'\s"\?', '"?'),   # space before quote+question
	(r'\s"\!', '"!'),   # space before quote+exclamation
]

# Simplify quotes, removing common errors
Q = [
	(r"[‘'’]", "'"), # single quote
	(r"[“\"”]",'"'), # double quote
	(r'\n"\s', '\n"'), # extra space after quote at start of line
	(r'""', '"'), # duplicate double quotes
	(r"''", '"'), # two single quotes to double-quote
]

# Dash-like things mapped to emdash
D = [
	(r"[—⸺⸻—~]{1,}", "—") # dashes
]

# Map ellipses and flag questionable
E = [
	(r"(?<!^)(\.\s?){3}\.", '. …'), # four dots -> period + ellipsis
	(r"""(?<!^)(\.\s?){2}\.""", ' … '), # three dots -> ellipsis	
	(r"(\. \s{0,}\.)", r'{{ \1 }}'), #  # two dots -> flagged ellipsis
]

# Section breaks
S = [
	(r"""\n\n\n""", r"\n\n---- \n\n"), # extra line to rst
]

# Extra spaces
T = [
	(r' {2,}', ' '), # multiple spaces together
	(r'\n ', '\n'), # spaces at beginning of line
]


# =====================

def de_allcap_first_word (text):
    all_cap_words = [w for w in re.findall(WORDS, text) if w.isupper() and len(w)>1]
    text = text.replace(all_cap_words[0], string.capwords(all_cap_words[0]), 1)
    return text

def fix_ocr_I (text):
    for i in I:
        text = re.sub(*i, text)
    return text

def fix_space_errors(text):
    for p in P:
        text = re.sub(*p, text)
    return text

def fix_extra_spaces(text):
    for t in T:
        text = re.sub(*t, text)
    text = text.replace("\n ", "\n")
    return text

def normalize_quotes(text):
    for q in Q:
        text = re.sub(*q, text)
    return text

def normalize_dashes(text):
    for d in D:
        text = re.sub(*d, text)
    return text

def normalize_ellipses(text):
    for e in E:
        text = re.sub(*e, text)
    return text

def normalize_section(text):
    for s in S:
        text = re.sub(*s, text)
    return text

def dehyphenate(text):
	HYPHENATED_WORDS = r"([^\s]+-\s?\n[^\s]+)"
	hyphenated_words = re.findall(HYPHENATED_WORDS, text)
	for split_word in hyphenated_words:
		pt1 = split_word.split()[0].strip('-')
		pt2 = split_word.split()[1]
		pt2_ltrs = ''.join([c for c in pt2 if c in string.ascii_letters])
		hyphenated = pt1 + pt2_ltrs in USUAL_WORDS
		if not hyphenated:
			compound = pt1 in USUAL_WORDS and pt2_ltrs in USUAL_WORDS
			unusual = not compound
		if hyphenated:
			joined_word = pt1 + pt2 + "\n"
		elif compound:
			joined_word = pt1 + '-' + pt2 + "\n"
		elif unusual:
			joined_word = "{{" + pt1 + '-' + pt2 + "}}" + "\n"
		text = text.replace(split_word, joined_word)
	return text

def warning_header(cat):
	h = "\n" + "="*21 + "\n" + cat.upper() + "\n" + "="*21 + "\n\n"
	return h

def flag_unusual_words(text):
	nonstandard_words = []
	unique_words = re.findall(WORDS, dehyphenate(text))
	for w in unique_words:
		if w.lower() not in USUAL_WORDS:
			nonstandard_words.append(w)
	counter = collections.Counter(nonstandard_words)
	dubious_words = []

	for c in counter.keys(): 
		# Contractions and possessive, first part is listed
		if "'" in c:
			for j in CONTRACTIONS:
				if c.endswith(j) and c.replace(j, "") in USUAL_WORDS:
					pass
		# Likely proper name: Capitalized and repeated
		elif counter[c] > 1 and c[0] in string.ascii_uppercase:
			pass
		elif all([t in string.digits for t in c]):
			pass
		else:
			dubious_words.append(c)
	if dubious_words:
		text = text + warning_header("unusual words")
		for d in dubious_words:
			text = text + d + "\n"
	return text

def flag_unpaired_double_quotes(text):
	warnings = ""
	for p in text.split(NEW_PARAGRAPH):
		if p.count('"') % 2 > 0:
			warnings += "¶: " + p[:20] + " ... \n"
			indices = [i for i, char in enumerate(p) if char == '"']
			for i in indices:
				warnings += '  ⸺ '
				warnings += p.replace('\n', " ")[max(0,i-10):min(i+10,len(p))]
				warnings += "\n"
	if warnings:
		warnings = warning_header('unusual double quotes') + warnings
	return text + warnings

def flag_unpaired_single_quotes(text):
	warnings = ""    
	for p in text.split(NEW_PARAGRAPH):
		num_apostrophes = len(re.findall(r"[A-Za-z]'[A-Za-z]", p))
		if (p.count("'")-num_apostrophes)%2 > 0:
			warnings += "¶: " + p[:20] + " ... \n"
			warnings += '  ' + str((p.count("'"))) + ' single quotes \n'
			warnings += '  ' + str(num_apostrophes) + ' apostrophe(s) \n'
			indices = [i for i, char in enumerate(p) if char == "'"]
			for i in indices:
				warnings += '  ⸺ '
				warnings += p.replace('\n', " ")[max(0,i-10):min(i+10,len(p))]
				warnings += "\n"
			warnings += "\n"
	if warnings:
		warnings = warning_header('unusual single quotes') + warnings
	return text + warnings

def normalize_paragraphs(text):
    """Ensure consistent paragraph spacing"""
    # Replace 3+ newlines with exactly 2
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text

TRANSFORMS = [
    normalize_quotes,
    normalize_dashes,
    normalize_ellipses,
    normalize_section,
    de_allcap_first_word,
    dehyphenate,
    fix_ocr_I,
    flag_unusual_words,
    flag_unpaired_double_quotes,
    flag_unpaired_single_quotes,
    fix_space_errors,
    fix_extra_spaces,
    normalize_paragraphs,
]

def clean_text(text):
    for transform in TRANSFORMS:
        text = transform(text)
    return text

# =====================
if __name__ == "__main__":

	with open(source_file) as my_file:
		lines = my_file.read()

	lines = clean_text(lines)

	with open(target_file, 'w') as output_file:
		output_file.write(lines)
