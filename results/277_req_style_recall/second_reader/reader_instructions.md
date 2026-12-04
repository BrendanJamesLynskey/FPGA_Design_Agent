Label each statement for each of these nine properties (true/false). Judge as a careful requirements reviewer would; there are no word lists.
- R01 vague: a vague or superfluous word or weak modal whose meaning is not fixed by a number (e.g. "fast", "adequate", "small", "may", "could", "should" used loosely).
- R02 escape: an escape clause or an open-ended list ("where possible", "as appropriate", "etc.", "such as").
- R03 andor: the literal "and/or".
- R04 compound: more than one required response in the statement (a second required action, a semicolon joining requirements, a second sentence adding a requirement).
- R05 unitless: a number that is a quantity but has no unit and no thing counted.
- R06 unbounded: a measured quantity (frequency, time, voltage, percentage) stated without a range or tolerance.
- R07 pronoun: a pronoun standing for a noun ("it", "its", "they", "this", "these" used as a pronoun). Names in capitals or code identifiers are not pronouns.
- R08 negative: the statement requires something NOT to happen, or uses a negative form ("shall not", "never", "no X", "none", "nothing", "not" before a verb). A numeric bound like "no more than 3" is not negative.
- R09 xref: a cross-reference instead of the content (a section, another requirement id, a file name the reader must open).
Output: a JSON list, one object per statement: {"id": ..., "R01": bool, ..., "R09": bool}.
