from django.db import migrations

SQL = """
CREATE OR REPLACE FUNCTION daylog_entry_integrity() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE parent_engineer uuid; parent_date date; sequence_number text;
BEGIN
    SELECT engineer_id, log_date INTO parent_engineer, parent_date
    FROM daylog_dailylog WHERE id = NEW.daily_log_id;
    IF parent_engineer IS DISTINCT FROM NEW.engineer_id OR parent_date IS DISTINCT FROM NEW.entry_date THEN
        RAISE EXCEPTION 'Time entry must match its parent engineer and date' USING ERRCODE = '23514';
    END IF;
    IF mod(NEW.hours, 0.25) <> 0 THEN
        RAISE EXCEPTION 'Time entry requires quarter-hour steps' USING ERRCODE = '23514';
    END IF;
    IF NEW.entry_no = '' OR NEW.entry_no IS NULL THEN
        sequence_number := nextval('daylog_entry_number')::text;
        NEW.entry_no := 'TE-' || lpad(sequence_number, greatest(6, length(sequence_number)), '0');
    END IF;
    RETURN NEW;
END $$;
"""


class Migration(migrations.Migration):
    dependencies = [("daylog", "0004_remove_timeentry_insert_insert_and_more")]
    operations = [
        migrations.RunSQL(
            SQL,
            SQL.replace("greatest(6, length(sequence_number))", "6"),
        )
    ]
