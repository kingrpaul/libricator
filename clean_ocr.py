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
source_file = "raw/chemical.txt"
target_file = "raw/chemical_output.txt"
dictionary_file = "words_dictionary.json"
extra_words_file = "words_extra.json"

# =====================
# REGEX PATTERNS
# =====================

SINGLE_QUOTE = r"[‘’]"
DOUBLE_QUOTE = r"[“\"”]"
DASH = r"[—⸺⸻—]{1,}"

DOTS_X4 = r"(?<!^)(\.\s?){3}\."
DOTS_X3 = r"""(?<!^)(\.\s?){2}\."""

NEWLINE_X3 = r"""\n\n\n"""

SPACE_BEFORE_PUNCT = r"\s([?!,;])"

BRACKET_ALONE = r"\s[\[\]]"
BRACKET_AFTER_LOWERCASE = r'([a-z])[\[\]]'
BRACKET_AFTER_CAP_J = r"\sJ[\{\]]\s"

VERTICAL_BAR_INSIDE_SPACES = r"(\s\| )"
VERTICAL_BAR_END_OF_LINE = r"""\s\|\n"""

HYPHENATED_WORDS = r"[^\s]+-\s?\n[^\s]+"

WORDS = r"""\b[\w‘'’]+\b"""
APOSTROPHES = r"[a-zA-z]+['‘’][a-zA-z]+"

NUMERIC_ONES = ' 1 '

# =====================
# OTHER ELEMENTS
# =====================

CONTRACTIONS = ["n't", "'ll", "'re", "'s"]

# =====================

def normalize_quotes(text):
    text = re.sub(SINGLE_QUOTE, "'", text)
    text = re.sub(DOUBLE_QUOTE, '"', text)
    return text

def normalize_dashes(text):
    return re.sub(DASH, "—", text)

def normalize_ellipses(text):
    text = re.sub(DOTS_X4, '. …', text)
    text = re.sub(DOTS_X3, ' … ', text)
    return text

def normalize_section_breaks(text):
	replace = r"\n\n---- \n\n"
	text = re.sub(NEWLINE_X3, replace, text)  
	return text

def as_paragraphs(text):
	text = re.sub("\n\n\n", "\n\n", text)
	return text.split("\n\n")

def remove_space_before_punctuation(text):
	text = re.sub(SPACE_BEFORE_PUNCT, r"\1", text)  
	return text

def remove_space_before_quote(text):
	# space after beginning opening quote
	match = r"""^"\s"""
	replace = '"'
	text = re.sub(match, replace, text)  
	# space after opening quote after period
	match = r'\.\s"\s'
	replace = '." '
	text = re.sub(match, replace, text)  
	# space after closing quote after comma
	match = r',\s"\s'
	replace = '," '
	text = re.sub(match, replace, text)  
	# space between ? and quote
	match = r'[?]\s"'
	replace = '?"'
	text = re.sub(match, replace, text)  
	# space between ! and quote
	match = r'[!]\s"'
	replace = '!"'
	text = re.sub(match, replace, text)  
	return text

def fix_ocr_errors_dup_double_quote(text):
	match = '""'
	replace = '"'
	text = re.sub(match, replace, text)  
	return text

def dehyphenate_words(text):
	matches = re.findall(HYPHENATED_WORDS, text)
	for match in matches:
		non_hyphenated = match.replace("-", "").replace("\n", "") + "\n"
		text = text.replace(match, non_hyphenated)
	return text

def find_apostrophes(text):
	return re.findall(APOSTROPHES, text)

def find_words(text):
    return re.findall(WORDS, dehyphenate_words(text))

def fix_ocr_errors_brackets(text):
    """Replace common OCR bracket misrecognitions."""
    text = re.sub(BRACKET_ALONE, ' I', text)  
    text = re.sub(BRACKET_AFTER_LOWERCASE, r'\1l', text)
    text = re.sub(BRACKET_AFTER_CAP_J, " I ", text)  
    return text

def fix_ocr_errors_vert_bars(text):
	text = re.sub(VERTICAL_BAR_INSIDE_SPACES, " I ", text)  
	text = re.sub(VERTICAL_BAR_END_OF_LINE, """ I\n""", text)  
	return text

def flag_sequential_periods(text):
	text = re.sub(r"(\. \s{0,}\.)", r'{{ \1 }}', text)
	return text

def fix_ocr_errors_numeric_one(text):
	text = re.sub(NUMERIC_ONES, ' I ', text)  
	return text

def flag_unusual_words(text):
	nonstandard_words = []
	with open(dictionary_file) as f:
		legit_words = json.load(f)
	with open("words_extra.json") as f:
		extra_words = json.load(f)
	legit_words = dict(legit_words, **extra_words)

	unique_words = find_words(text)
	for w in unique_words:
		if w.lower() not in legit_words:
			nonstandard_words.append(w)
	counter = collections.Counter(nonstandard_words)
	dubious_words = []

	for c in counter.keys(): 
		# Contractions and possessive, first part is listed
		if "'" in c:
			for j in CONTRACTIONS:
				if c.endswith(j) and c.replace(j, "") in legit_words:
					pass
		# Likely proper name: Capitalized and repeated
		elif counter[c] > 1 and c[0] in string.ascii_uppercase:
			pass
		else:
			dubious_words.append(c)

	text = text + "\n" + "="*13 + "\n" + "DUBIOUS WORDS" + "\n" + "="*13 + "\n\n"
	for d in dubious_words:
		text = text + d + "\n"
	return text

def flag_unpaired_double_quotes(text):
	paras = as_paragraphs(text)
	warnings = "\n" + "="*21 + "\n" + "DUBIOUS DOUBLE QUOTES" + "\n" + "="*21 + "\n\n"
	for p in paras:
		if p.count('"') % 2 > 0:
			warnings += "¶: " + p[:20] + " ... \n"
			indices = [i for i, char in enumerate(p) if char == '"']
			for i in indices:
				warnings += '  ⸺ '
				warnings += p.replace('\n', " ")[max(0,i-10):min(i+10,len(p))]
				warnings += "\n"
	return text + warnings

def flag_unpaired_single_quotes(text):
	paras = as_paragraphs(text)
	warnings = "\n" + "="*21 + "\n" + "DUBIOUS SINGLE QUOTES" + "\n" + "="*21 + "\n\n"
	for p in paras:
		num_apostrophes = len(re.findall(r"[a-z]'[a-z]", p))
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
	return text + warnings

TRANSFORMATION_PIPELINE = [
    normalize_quotes,
    normalize_dashes,
    normalize_ellipses,
    normalize_section_breaks,
    remove_space_before_punctuation,
    remove_space_before_quote,
    dehyphenate_words,
    fix_ocr_errors_brackets,
    fix_ocr_errors_vert_bars,
    fix_ocr_errors_numeric_one,
    fix_ocr_errors_dup_double_quote,
    flag_sequential_periods,
    flag_unusual_words,
    flag_unpaired_double_quotes,
    flag_unpaired_single_quotes,
]

def clean_text(text):
    """Apply all transformations in sequence"""
    for transform in TRANSFORMATION_PIPELINE:
        text = transform(text)
    return text

# =====================
if __name__ == "__main__":

	with open(source_file) as my_file:
		lines = my_file.read()

	lines = clean_text(lines)

	with open(target_file, 'w') as output_file:
		output_file.write(lines)