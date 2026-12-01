# Task 4 — Your year as a service

Turn your task 3 into a web service. People upload their listening history and get back their year in music, as JSON and as a web page they would want to show their friends.

## What the service does

- It accepts a history like `history.json` of task 3 and stores it. Different people can upload their histories, and each of them gets a way to ask for theirs later, for example an id.
- For a stored history and a year, it answers with the year in music as JSON, the same as task 3 gives. How many artists and tracks to list can be chosen; 5 if not.
- For the same, it answers with an HTML page that shows at least the minutes, the top artists and the top tracks. The design is yours.
- When a request is wrong, for example the body is not a history, the year is missing or the history does not exist, it answers with a clear error and a fitting HTTP status code instead of crashing.
- It keeps the uploaded histories on disk, so they are still there after the service is stopped and started again.

You design the endpoints yourself: the paths, the methods, the parameters and the answers.

## Running it

The service listens on port 8000.

If you know Docker, you can use it.

You may use any framework, or none. If you use one, say in your `README.md` how to install it.

## Your README.md

- How to start the service.
- Every endpoint: the method and path, the parameters, what it answers, errors included, and a `curl` example.
- In a few sentences, how your service stores the data and why it survives a restart.

Tests are recommended but not required, for example tests that call your endpoints. If you write them, say how to run them.

## Reading (not mandatory)

- [An overview of HTTP](https://developer.mozilla.org/en-US/docs/Web/HTTP/Overview) and [HTTP status codes](https://developer.mozilla.org/en-US/docs/Web/HTTP/Status)
- [`http.server`](https://docs.python.org/3/library/http.server.html), or a framework such as [Flask](https://flask.palletsprojects.com/en/stable/quickstart/) or [FastAPI](https://fastapi.tiangolo.com/tutorial/first-steps/)
- If you use Docker: [Docker: get started](https://docs.docker.com/get-started/)
- [curl tutorial](https://curl.se/docs/tutorial.html)
