# Backups of VOCHE

Every day the server makes a locked copy of the whole database and of the files members uploaded, and puts it in another
place. This page says how to switch that on, how to test it, and what to do when the data is lost.

| What | How |
| --- | --- |
| When | Once a day, the first time the server is awake. It is woken on working days, and while it sleeps nothing changes |
| What is in it | Every table, the SQL files that make the tables, and the files of the members |
| Check | Each backup is read back and compared before it counts |
| Kept | The last 7 days, and one of each week. None is older than 35 days when the next one is made |
| Locked with | `BACKUP_KEY`. **Without this key nobody can open a backup** |
| Where to look | Admin portal, Audit log, System health. Admins can also make one there. After three failures in a day they get a notification |

## Switch it on

1. Make a bucket at a storage company that works like Amazon S3. Not the one that has the database: a backup is of little
   use if both are lost together. The live site and the test site need **a bucket each**, or they delete each other's backups.
2. Set the bucket to private, and to keep only the last version of a file. Otherwise deleted backups stay there.
3. Make a key that can only read, write and delete in that bucket.
4. Fill in these settings of the server and start it again:

   | Setting | Value |
   | --- | --- |
   | `BACKUP_STORAGE` | `s3` |
   | `BACKUP_S3_BUCKET` | the name of the bucket |
   | `BACKUP_S3_ENDPOINT_URL` | the S3 address of the company, with `https://` |
   | `BACKUP_S3_REGION` | the region in that address |
   | `BACKUP_S3_ACCESS_KEY_ID`, `BACKUP_S3_SECRET_ACCESS_KEY` | the key of step 3 |
   | `BACKUP_KEY` | a long random text, at least 32 characters. Most hosts can generate one |

5. Save a copy of `BACKUP_KEY` in a password manager, together with the key of the bucket. Two people should be able to get
   at it. If the key changes, the backups made before can only be opened with the old one.
6. In the admin portal, press **Make one now**. It should say "Working".

## Test it: every three months, and after a big change

A backup only counts once it has been brought back. On a computer with Python and PostgreSQL, put the `BACKUP_` settings of
the server in `backend/.env`, then run from the `backend` folder:

```
python -m app.scripts.restore_backup list
python -m app.scripts.restore_backup test
```

`test` brings the newest backup back into a new database on that computer, compares every table, and deletes that database
again. The real VOCHE isn't touched. It should end with "It worked". Take the settings out of the file afterwards.

## The data is lost

Was something deleted by mistake a few hours ago? The database company may still have it: on its free plan, Neon can go back
a few hours by itself ("Restore" in its console). Look there first, because a backup is up to a day old.

Otherwise:

1. Stop the server, so nobody writes in the broken database.
2. Make a **new, empty** database. A backup never goes into one that has something in it.
3. On a computer with the `BACKUP_` settings in `backend/.env`, also add the address of the new database as
   `RESTORE_DATABASE_URL` to the environment, and run:

   ```
   python -m app.scripts.restore_backup list
   python -m app.scripts.restore_backup restore 20261230T060312Z
   ```

   Without a time it takes the newest. If the uploaded files are lost too, put the `STORAGE_BACKEND` and `S3_` settings of
   the server in the file as well and add `--files`: it only puts back what is missing.
4. Give the server the address of the new database (`DATABASE_URL`) and start it.
5. Open VOCHE, sign in, and look at a few pages. Then make a new backup.

Accounts that were deleted after the day of the backup are deleted again by themselves. What people wrote after that day is
gone: tell them.

## Good to know

- The free plan of the database counts what is read from it, 5 GB a month. A backup reads everything once a day, so above
  about 100 MB it is time for a paid plan. The size is in the table `backups` (`read_bytes`).
- A new table or column is in the backup by itself.
