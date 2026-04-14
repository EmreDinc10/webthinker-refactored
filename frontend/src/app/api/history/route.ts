import { NextResponse } from "next/server";
import { getServerSession } from "next-auth/next";
import type { Session } from "next-auth";

import { authOptions } from "@/app/api/auth/[...nextauth]/route";
import dbConnect from "@/lib/mongoose";
import Report from "@/models/Report";

export async function GET() {
  try {
    const session = (await getServerSession(authOptions)) as Session | null;

    if (!session?.user?.email) {
      return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
    }

    await dbConnect();

    const reports = await Report.find({ userId: session.user.email })
      .sort({ createdAt: -1 })
      .lean();

    return NextResponse.json(reports);
  } catch (error) {
    console.error("Failed to load report history", error);
    return NextResponse.json({ error: "Failed to load report history" }, { status: 500 });
  }
}

export async function POST(request: Request) {
  try {
    const session = (await getServerSession(authOptions)) as Session | null;

    if (!session?.user?.email) {
      return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
    }

    const body = await request.json();
    const { query, content } = body ?? {};

    if (!query || !content) {
      return NextResponse.json(
        { error: "Query and content are required" },
        { status: 400 },
      );
    }

    await dbConnect();

    const report = await Report.create({
      userId: session.user.email,
      query,
      content,
    });

    return NextResponse.json(report, { status: 201 });
  } catch (error) {
    console.error("Failed to save report", error);
    return NextResponse.json({ error: "Failed to save report" }, { status: 500 });
  }
}
