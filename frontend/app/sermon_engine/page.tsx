"use client";

import { useEffect, useState } from "react";
import { Search, CirclePlus, CircleMinus, BookOpen, Download} from "lucide-react";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../components/ui/select";
import Image from 'next/image';
import { Input } from "../components/ui/input";
import biblioslogo from '@/app/images/Biblios_Logo.png';

interface Verse {
  id: string;
  reference: string;
  text: string;
  book: string;
  bookId: string;
  chapter: string;
  verse: string;
}

const Index = () => {
  const [searchTerm, setSearchTerm] = useState("");
  const [isTyping, setIsTyping] = useState(false);
  const [results, setResults] = useState<any[]>([]);

  const handleSearch = async () => {  
    try {
      const res = await fetch("http://localhost:8000/api/search", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ query: searchTerm }),
      });

      const data = await res.json();
      console.log("data.results:", data.results);
      setResults(Object.values(data.results));


      console.log("Search results:", data);
      console.log("Is array:", Array.isArray(data.results));
    } catch (error) {
      console.error("Search error:", error);
    }
  };

  return (
    <div className="word-study mt-50 bg-white">
      <div className="h-screen bg-gradient-to-br">
        <div className="container mx-auto">
          {/* Header */}
        <div className="text-center mb-12">
            <h1 
              className={`font-bold welcome-size flex justify-center gap-1`}>
              <span>
                <Image
                src={biblioslogo}
                alt="Biblios Logo"
                width={400}
                />
              </span>

            </h1>
            <div className={`font-sans font-medium text-3xl md:text-2xl text-biblios-sec_green mt-3 mb-3 tracking-tight`}>
              Sermon Search Engine
              </div>
          </div>
          
          {/* Search Section */}
          <div className="max-w-4xl mx-auto mb-12">
            <div className="w-full md:w-[700px] mx-auto relative group mb-4">
              <Search
                className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-600"
                size={18}
              />
              <Input
                type="text"
                placeholder="Enter a topic, scripture, question to search for sermons..."
                value={searchTerm}
                onChange={(e) => {
                  setSearchTerm(e.target.value);
                  setIsTyping(true);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    handleSearch();
                  }
                }}
                  className="
                    h-[44px]
                    pl-10
                    text-black
                    text-sm
                    bg-white/80
                    border border-slate-200
                    rounded-xl
                    shadow-md
                    focus:shadow-lg
                  "
                  />
            </div>
            <p>Result count: {results.length}</p>
            <div className="max-w-4xl mx-auto mt-10">
              {results.map((r, i) => {
                const videoId = r[0].source_url
                  ? new URL(r[0].source_url).searchParams.get("v")
                  : null;

                return (
                  <div key={i} className="border p-4 rounded mb-6 shadow-sm">
                    <p className="text-lg font-semibold">{r.text}</p>
                    
                    <p className="text-sm text-gray-500 mt-2">
                      Score: {r[0].score?.toFixed(3)}
                    </p>

                    {r[0].start_time_seconds && (
                      <p className="text-blue-500 text-sm">
                        Timestamp: {r[0].start_time_seconds}s
                      </p>
                    )}

                    {videoId && (
                      <iframe
                        width="100%"
                        height="315"
                        className="mt-4 rounded"
                        src={`https://www.youtube.com/embed/${videoId}?start=${r.start_time_seconds}`}
                        title="Sermon"
                        allowFullScreen
                      />
                    )}
                  </div>
                );
              })}
            </div>
            </div>
        </div>
      </div>
    </div>
  );
};

export default Index;