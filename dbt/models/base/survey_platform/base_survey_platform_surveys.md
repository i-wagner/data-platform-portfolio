{% docs survey_platform_survey_name %}
Name of a survey as shown in the survey application UI. Name are case sensitive, but
distinct (i.e, surveys named "Test" and "test" can exist, but each name can only
be assigned once).
{% enddocs %}

{% docs survey_platform_survey_description %}
Description of the survey as entered by the user when creating the survey in the
survey application UI.

NOTE that surveys without description are represented as an empty string,
not NULLs.
{% enddocs %}

{% docs survey_platform_survey_countries %}
Array with countries where a particular survey was run in.

NOTE that this column is not mandatory when creating a survey in  survey application,
meaning, an empty array just means that a user did not provide this information
during survey creation.
{% enddocs %}

{% docs survey_platform_survey_status %}
Status of the survey ("inactive" or "active").
{% enddocs %}

{% docs survey_platform_n_survey_pages %}
Number of pages in the survey.

NOTE that this column can be zero for surveys without a survey schema and/or
without questions. Test surveys sometimes appear in this shape.
{% enddocs %}

{% docs survey_platform_survey_created_at %}
Timestamp of survey creation.
{% enddocs %}
