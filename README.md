# Wastewater CHP analysis

A local browser app for comparing combined heat and power options on a wastewater anaerobic digester. The calculation follows the systems map: feedstock and digester design produce biogas, four CHP technologies convert that biogas, and the plant energy balance produces grid offset, emissions, payback, and net present value.



## Run

Requires Node and Python 3.9 or newer. The Python side uses only the standard library.

```bash
npm install
npm run dev
```

Open the URL Vite prints, usually `http://localhost:5173`. `npm run dev` and `npm run preview` also start the Python calculation server on `http://127.0.0.1:8401`, and Vite forwards `/api` requests to it. To run the server on its own, use `npm run api` and start Vite with `CHP_EXTERNAL_API=1`. `CHP_PORT` changes the port and `PYTHON` changes the interpreter.

```bash
npm test        # Python unittest suite in python/tests
npm run build
```


