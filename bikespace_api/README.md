# BikeSpace API
The API service is a python Flask application paired with a Postgres database.

## Prerequisites

To develop the API locally you'll require the following things:
 - Python version 3.12.0 or greater
 - Docker (docker daemon) running to launch Postgres database container
 - Set up local secrets used by flask-security using a `.env` file (see instructions in `/example.env`)

Several tasks (e.g. running the API locally, running certain tests) require a database to be running, but the make targets will take care of launching a Postgres container for you as long as you have Docker running.

To stop the API containers, run `make dev-api-stop`.

## Running the API service

There are various make targets to help run/build tasks.
Running the backend service:
```shell 
$ make dev-api
```
The development server should now be running at `localhost:8000`

## API Docs

The OpenAPI docs are automatically generated using [flask-smorest](https://flask-smorest.readthedocs.io/en/latest/openapi.html), based on the [marshmallow](https://marshmallow.readthedocs.io/en/latest/) schemas used for endpoints.

The assets used to serve the OpenAPI docs are vendorized (saved to `bikespace_api/bikespace_api/static`). To update these assets, simply copy over the new files from the [swagger-ui `dist` folder](https://github.com/swagger-api/swagger-ui/tree/master/dist).


## API Style and Structure

Generally, API functionality is set up as follows:

- Each functional unit of the API is defined as its own flask-smorest blueprint
- Database set-up is defined using Flask/SQLAlchemy models in a `*_models.py` file
- The API interface is defined using Marshmallow schemas in a `*_schemas.py` file
- The API endpoints are defined using Flask routes and Marshmallow schemas in a `*_routes.py` file
- Flask-Admin interfaces for working with the data are set up in a `*_views.py` file

Within models, schemas, and views, try to follow this order:

Metadata (e.g. `__table_name__`)

Fields:

1. Primary keys
2. Core fields
   - User provided/modifiable fields (including admin-only fields)
   - User provided/modifiable relationships
3. Automatic fields
   - Other relationships (e.g. determined by a user action on another model/schema/view)
   - Automatically-computed fields, e.g. submitted_datetime
   - Column properties
4. Field constraints, if applicable

Properties and methods:

1. __init__ method
2. computed properties
3. methods

Finally, logic for some complex computed properties, e.g. requiring queries that join to other tables and models, may need to be defined outside the model definition entirely.


## Pytest Tips

Common items needed by tests (e.g. a configured instance of the Flask application) are provided via [pytest fixtures](https://docs.pytest.org/en/stable/how-to/fixtures.html). Fixtures specified in `conftest.py` can be used by adding them to the test function parameters and do not need to be imported (see: [fixtures reference](https://docs.pytest.org/en/stable/reference/fixtures.html#conftest-py-sharing-fixtures-across-multiple-files)).

When developing locally, you can use `make test-api-terminal` command to show the coverage breakdown.

## Observing the database directly

There are several options for clients that will allow you to interact with the database. Two examples:

- [Postico](https://eggerapps.at/postico2/)
- [pgAdmin](https://www.pgadmin.org/) - default installed with Postgres

To connect and view:

- Register a connection (localhost:5432 with user `postgres` and password `postgres`)
- On pgAdmin right-click the `bikespace_dev` or `bikespace_test` database and select Refresh. The database tables are under Schemas. You can right-click a table and select View/Edit Data to see the entries.
- On Postico, click on the `bikespace_dev` or `bikespace_test` database and then click on the table in the left-hand menu.


## Troubleshooting - multiple services using port 5432

You may run into this error if you have your own installation of Postgres already running or if there is a Postgres client listening on the 5432 port before the database Docker container launches.

(If you are running Postgres.app, then you can just close the application and the server should stop.)

On macos:

```bash
# list the processes running using the port
# may not include background postgres server if you have it installed
$ lsof -i :5432 

# stop local database, replace $VERSION with what you have installed
# postgres --version may help if you don't know
$ sudo -u postgres pg_ctl -D /Library/PostgreSQL/$VERSION/data stop
```

If `postgres` or `pg_ctl` don't work for you, you might need to add postgres to your `.bash_profile` or `.zshrc` file by adding a line like this (replace 18 with your version number):

```
export PATH="/Library/PostgreSQL/18/bin/:$PATH"
```

## Adding and Testing Database Migrations

In production, migrations are automatically applied on deployment. In development, you will have to create migration scrips and then apply and test them manually.

Creating and applying a migration script:

1. Make and save schema changes, e.g. in `./bikespace_api/bikespace_api/submissions/submissions_models.py` or `./bikespace_api/bikespace_api/admin/admin_models.py`
2. Run `make migrate-db`. (A migration file will be generated, you can optionally add a descriptive title using the docstring at the top.)
3. Run `make upgrade-db` to apply the schema changes to your database.

Testing a migration script:

1. While the api is running for development (e.g. `make dev-api`), run `make downgrade-db`. You should see the database revert to the previous schema.
2. Run `make upgrade-db`. You should see the database update to the newest schema.
3. Perform additional tests to confirm that a migrated database returns the correct results in use.


## Validating Docker Compose Files

To validate that the syntax for a docker compose file (e.g. `compose-prod.yaml`) is correct, you can run the following with dummy values for any required variables:

```sh
SERVICE_PASSWORD_64_BIKESPACESECRETKEY=x \
SERVICE_PASSWORD_64_PASSWORDSALT=x \
SEED_USER_EMAIL=x \
SERVICE_PASSWORD_64_SEEDUSERPASSWORD=x \
SERVICE_USER_POSTGRES=x \
SERVICE_PASSWORD_64_POSTGRES=x \
RESTIC_PASSWORD=x \
BACKUP_S3_ENDPOINT=x \
BACKUP_S3_BUCKET=x \
BACKUP_S3_ACCESS_KEY=x \
BACKUP_S3_SECRET_KEY=x \
docker compose \
--file bikespace_api/docker/compose-prod.yaml \
config -q

# other compose commands to test
docker compose \
--file bikespace_api/docker/compose-prod.yaml \
--file bikespace_api/docker/compose-prodtest.yaml \
config -q

docker compose \
--file bikespace_api/docker/compose-prod.yaml \
--file bikespace_api/docker/compose-standalone.yaml \
config -q
```