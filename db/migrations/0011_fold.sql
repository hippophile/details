-- library-search-rows: fold(text) for search. Lower case (Greek capitals mapped explicitly, so it does not depend on the
-- database locale), Greek accents and diaeresis removed, final sigma -> sigma, combining acute/diaeresis dropped.
-- % and _ are untouched: callers escape them in the LIKE pattern and fold both sides with this same function.
CREATE FUNCTION fold(t text) RETURNS text
    LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
    RETURN translate(lower(t),
                     'ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩΆΈΉΊΌΎΏΪΫάέήίόύώϊϋΐΰς' || U&'\0301\0308',
                     'αβγδεζηθικλμνξοπρστυφχψωαεηιουωιυαεηιουωιυιυσ');
