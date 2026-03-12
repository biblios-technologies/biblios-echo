import { NextResponse } from "next/server";

export async function POST(req: Request) {
  try {
    const { query } = await req.json();

    console.log("Frontend query:", query);

    // Send query to FastAPI backend
    const res = await fetch("http://localhost:8000/api/search", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        query: query,
        limit: 4
      }),
    });

    const data = await res.json();

    return NextResponse.json(data);

  } catch (error) {
    console.error("Search route error:", error);

    return NextResponse.json(
      { error: "Search failed" },
      { status: 500 }
    );
  }
}