/*
This macro overwrites dbt's default schema naming convention with a with a
custom rule.

By default, dbt generates the schema name for a model by appending a custom
schema to a taget schema (the latter is defined in `profiles.yml`). For example,
a model with a custom schema `base` and a target schema `base` will be buil in a
schema `base_base`

This macro changes thhsid efault behavior by forcing dbt to only use the custom
schema when building the schema name. For example, a model with a custom schema
`base` and a target schema `base` will be buil in a schema `base`.

Note:
dbt warns to **not** use this particular configuration. However, this assumes
that each dev runs against the same databse; on our stack each dev, however, gets
their own database, so this practice is safe for our particular setup.
*/

{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- set default_schema = target.schema -%}
    {%- if custom_schema_name is none -%}
        {% do exceptions.raise_compiler_error("Schema name is not defined in `dbt_project.yml`") %}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
