import mongoose, { Schema, Document } from 'mongoose';

export interface IReport extends Document {
  userId: string;
  query: string;
  content: string;
  createdAt: Date;
}

const ReportSchema: Schema = new Schema({
  userId: { type: String, required: true },
  query: { type: String, required: true },
  content: { type: String, required: true },
  createdAt: { type: Date, default: Date.now },
});

export default mongoose.models.Report || mongoose.model<IReport>('Report', ReportSchema);
